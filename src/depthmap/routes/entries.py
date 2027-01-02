"""Questions, the answers to them, and questions about earlier answers."""

import logging
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BeforeValidator, StringConstraints

from depthmap import made_up
from depthmap.accounts import Refused
from depthmap.limits import RateLimiter
from depthmap.models import (
    AskReply,
    AskRequest,
    CreateEntryRequest,
    Entry,
    Person,
    Question,
    QuestionV2,
    storable,
)
from depthmap.pipeline import DailyLimitReached
from depthmap.questions import NOT_BETWEEN_SESSIONS, easy_question
from depthmap.safety import SafeResponse
from depthmap.shared import (
    ANALYSIS_FAILED,
    BUSY,
    CONFLICT,
    NOT_FOUND,
    NOT_SIGNED_IN,
    OVER_A_LIMIT,
    TOKEN_NEEDED,
    Services,
    Shared,
    SignedIn,
    Token,
    Visitor,
    need_person,
)

logger = logging.getLogger(__name__)
router = APIRouter()

EntryId = Annotated[str, BeforeValidator(storable)]
QuestionId = Annotated[str, StringConstraints(max_length=64)]

# in a row. Every reply ends with a question, so without a limit it would never stop
MAX_FOLLOW_UPS = 2
# how long the same words count as the same answer, sent once more
SENT_AGAIN = timedelta(hours=1)


def follow_up_question(entry_id: str, person: Person, s: Services) -> Question:
    """The question the model asked back about an entry, if it can still be answered."""
    entry = earlier = s.own_entry(entry_id, person)
    # the keyword program ends every reply with the same line, whatever the answer was
    shown = s.pipeline_for(person).may_be_shown(entry) and not s.is_client(person)
    if entry.analysis is None or entry.provider == "fake" or not shown:
        raise HTTPException(409, "this entry has no question to answer")
    in_a_row = 0
    while earlier and earlier.follow_up_to:
        in_a_row += 1
        earlier = s.repo.get(earlier.follow_up_to)
    if in_a_row >= MAX_FOLLOW_UPS:
        raise HTTPException(409, "no more follow-up questions here, take the next question")
    text = entry.analysis.follow_up_question
    return Question(id=entry.question_id, category="follow-up", text=text)


@contextmanager
def place(text: str, token: Token, s: Services):
    """Keep a place at the model for one text of a signed-in person, or turn it away."""
    person = need_person(token, s)
    # a flagged text needs no model, so it takes no place from one
    if not s.pipeline.phrase_lists_flag(text):
        with s.taking_place:
            # a text sent again before its first reply came would be read and stored twice
            if (person.id, text) in s.being_read or len(s.being_read) >= s.model_places:
                raise HTTPException(503, "too busy, try again in a minute", {"Retry-After": "60"})
            s.being_read.add((person.id, text))
    try:
        yield person
    finally:
        s.being_read.discard((person.id, text))


def count_text(request: Request, text: str, person: Person, s: Services) -> None:
    """Count one text against the limits of the address it came from."""
    # a flagged text is counted too: the 429 carries the crisis lines, and nothing is stored
    s.count(s.limiter, request, "answers")
    # no model reads a flagged text. And without the header all visitors look like one, who would
    # use up the day for the others
    if s.pipeline.phrase_lists_flag(text) or not s.has_address(request):
        return
    limited = s.pipeline_for(person).settings.daily_model_answers
    if limited and not s.day_limiter.allow(s.address(request)):
        raise DailyLimitReached("too many answers from this address, try again tomorrow")


def count_in_example(text: str, person: Person, limit: RateLimiter, s: Services) -> None:
    """Count what a visitor writes as a made-up person. A flagged text is never turned away here:
    whoever typed it gets the fixed reply."""
    counted = person.made_up_name and not s.pipeline.phrase_lists_flag(text)
    if counted and not limit.allow(made_up.set_of(person)):
        raise Refused("example_full")


def themes_only(entry: Entry) -> Entry:
    """An entry as someone with a therapist gets it, without what the model wrote to them. Answers
    from before the invitation still have that."""
    return entry.model_copy(update={"analysis": entry.analysis and entry.analysis.themes_only()})


def sent_before(
    question: Question | QuestionV2, body: CreateEntryRequest, person: Person, s: Services
) -> Entry | SafeResponse | None:
    """The reply to the same answer, when it was sent once already and that reply got lost."""
    pipeline = s.pipeline_for(person)
    newest = s.repo.list(person.id, limit=1)
    if not newest:
        return None
    last = newest[0]
    sent = (question.id, body.follow_up_to, body.response)
    same = (last.question_id, last.follow_up_to, last.response) == sent
    if not same or datetime.now(UTC) - last.created_at >= SENT_AGAIN:
        return None
    # not read again: the model could find nothing the second time
    if last.risk and last.risk.flagged:
        return pipeline.safe_response
    # one from before the invite code, or that passed less of the risk check than is on now, is
    # read again
    return last if pipeline.may_be_shown(last) else None


@router.get("/questions")
def list_questions(s: Shared) -> list[Question] | list[QuestionV2]:
    return s.bank.questions


# declared before /questions/{question_id}, or "next" would be read as an id
@router.get("/questions/next")
def next_question(
    visitor: Visitor,
    s: Shared,
    skip: Annotated[list[QuestionId], Query(max_length=50)] = (),
) -> Question | QuestionV2:
    """The next question for this person. One in skip is left out, unless that leaves none."""
    is_client = visitor is not None and s.is_client(visitor)
    never = NOT_BETWEEN_SESSIONS if is_client else ()
    history = s.repo.question_history(visitor.id) if visitor else []
    first = made_up.first_question(visitor, len(history)) if visitor and not skip else None
    if is_client and first is None:
        easy = easy_question(history, skip)
        first = easy if easy and s.bank.get(easy) else None
    return s.bank.next(history, pinned_id=first, skip=skip, never=never)


@router.get("/questions/{question_id}", responses=NOT_FOUND)
def get_question(question_id: str, s: Shared) -> Question | QuestionV2:
    question = s.bank.get(question_id)
    if question is None:
        raise HTTPException(404, "question not found")
    return question


@router.post(
    "/entries",
    status_code=201,
    responses=TOKEN_NEEDED | CONFLICT | ANALYSIS_FAILED | OVER_A_LIMIT | BUSY,
)
def create_entry(
    body: CreateEntryRequest, request: Request, token: Token, s: Shared
) -> Entry | SafeResponse:
    with place(body.response, token, s) as person:
        share, is_client = s.share_of(person), s.is_client(person)
        if body.follow_up_to is None:
            question = get_question(body.question_id, s)
        else:
            question = follow_up_question(body.follow_up_to, person, s)
        reply = sent_before(question, body, person, s)
        if reply is None:
            count_text(request, body.response, person, s)
            count_in_example(body.response, person, s.demo_answers, s)
            reply = s.pipeline_for(person).submit(
                question, body.response, person.id, body.follow_up_to, is_client
            )
    if share and isinstance(reply, SafeResponse):
        reply = s.pipeline_for(person).fixed_reply(share.emergency)
    if is_client and isinstance(reply, Entry):
        reply = themes_only(reply)
    if isinstance(reply, Entry):
        logger.info("stored entry %s for question %s", reply.id, question.id)
    else:
        logger.info("an answer to question %s was flagged", question.id)
    return reply


@router.post("/ask", responses=NOT_SIGNED_IN | ANALYSIS_FAILED | OVER_A_LIMIT | BUSY)
def ask_about_entries(
    body: AskRequest, request: Request, token: Token, s: Shared
) -> AskReply | SafeResponse:
    asking = need_person(token, s)
    # before any limit or model
    if asking.made_up_name or s.is_client(asking):
        raise Refused("made_up" if asking.made_up_name else "no_replies")
    with place(body.question, token, s) as person:
        count_text(request, body.question, person, s)
        return s.pipeline_for(person).ask(body.question, person.id)


@router.get("/entries", responses=NOT_SIGNED_IN)
def list_entries(
    person: SignedIn, s: Shared, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[Entry]:
    entries = s.repo.list(person.id, limit)
    if s.is_client(person):
        return [themes_only(entry) for entry in entries]
    return entries


@router.get("/entries/{entry_id}", responses=TOKEN_NEEDED)
def get_entry(entry_id: EntryId, person: SignedIn, s: Shared) -> Entry:
    entry = s.own_entry(entry_id, person)
    return themes_only(entry) if s.is_client(person) else entry


@router.delete("/entries/{entry_id}", status_code=204, responses=TOKEN_NEEDED)
def delete_entry(entry_id: EntryId, person: SignedIn, s: Shared) -> None:
    """Delete one entry and the answers to its follow-up questions."""
    s.own_entry(entry_id, person)
    s.repo.delete_entry(person.id, entry_id)
