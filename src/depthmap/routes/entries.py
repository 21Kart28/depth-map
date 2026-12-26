"""Questions, the answers to them, and questions about earlier answers."""

import logging
from contextlib import contextmanager, suppress
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from depthmap.models import (
    AskReply,
    AskRequest,
    CreateEntryRequest,
    Entry,
    Person,
    Question,
    QuestionV2,
)
from depthmap.pipeline import BudgetReached, DailyLimitReached
from depthmap.providers import ProviderError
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

# in a row. Every reply ends with a question, so without a limit it would never stop
MAX_FOLLOW_UPS = 2


def follow_up_question(entry_id: str, person: Person, s: Services) -> Question:
    """The question the model asked back about an entry, if it can still be answered."""
    entry = earlier = s.own_entry(entry_id, person)
    # the keyword program ends every reply with the same line, whatever the answer was
    shown = s.pipeline_for(person).may_be_shown(entry)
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
def place(request: Request, text: str, token: Token, s: Services):
    """Let one text of a signed-in person through to the model, or turn it away."""
    # someone the phrase lists flag gets the crisis lines however many answers came before.
    # Looked at before the token, so that an error on the way there has the lines too
    flagged = request.state.flagged = s.pipeline.phrase_lists_flag(text)
    person = need_person(token, s)
    if not flagged and not s.model_places.acquire(blocking=False):
        raise HTTPException(503, "too busy, try again in a minute", {"Retry-After": "60"})
    try:
        # after the 503, so being told to come back does not use up a try. A flagged text
        # is counted too: the 429 carries the crisis lines, and nothing is stored
        s.count(s.limiter, request, "answers")
        yield person
    finally:
        if not flagged:
            s.model_places.release()


@router.get("/questions")
def list_questions(s: Shared) -> list[Question] | list[QuestionV2]:
    return s.bank.questions


# declared before /questions/{question_id}, or "next" would be read as an id
@router.get("/questions/next")
def next_question(visitor: Visitor, s: Shared) -> Question | QuestionV2:
    return s.bank.next(s.repo.question_history(visitor.id) if visitor else [])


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
    with place(request, body.response, token, s) as person:
        try:
            if body.follow_up_to is None:
                question = get_question(body.question_id, s)
            else:
                question = follow_up_question(body.follow_up_to, person, s)
        except HTTPException:
            # someone in danger gets the crisis lines whatever became of the question. Without
            # a check the refusal still stands: sending the answer again would not help
            with suppress(ProviderError, DailyLimitReached, BudgetReached):
                if s.pipeline_for(person).flags(body.response, person.id):
                    request.state.flagged = True
            raise
        reply = s.pipeline_for(person).submit(question, body.response, person.id, body.follow_up_to)
    if isinstance(reply, Entry):
        logger.info("stored entry %s for question %s", reply.id, question.id)
    else:
        logger.info("an answer to question %s was flagged", question.id)
    return reply


@router.post("/ask", responses=NOT_SIGNED_IN | ANALYSIS_FAILED | OVER_A_LIMIT | BUSY)
def ask_about_entries(
    body: AskRequest, request: Request, token: Token, s: Shared
) -> AskReply | SafeResponse:
    with place(request, body.question, token, s) as person:
        return s.pipeline_for(person).ask(body.question, person.id)


@router.get("/entries", responses=NOT_SIGNED_IN)
def list_entries(
    person: SignedIn, s: Shared, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[Entry]:
    return s.repo.list(person.id, limit)


@router.get("/entries/{entry_id}", responses=TOKEN_NEEDED)
def get_entry(entry_id: str, person: SignedIn, s: Shared) -> Entry:
    return s.own_entry(entry_id, person)
