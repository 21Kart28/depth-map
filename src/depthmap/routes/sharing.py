"""Invitations, what a client lets a therapist see, what the therapist reads, and the example."""

import secrets
from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BeforeValidator

from depthmap import made_up
from depthmap.accounts import Refused, token_hash
from depthmap.map import ThemeAction
from depthmap.models import Entry, Person, storable
from depthmap.pipeline import BudgetReached, DailyLimitReached, FlaggedNotStored, NotChecked
from depthmap.providers import ProviderError
from depthmap.routes.entries import count_in_example, count_text, place
from depthmap.shared import (
    BUSY,
    CONFLICT,
    NOT_ALLOWED,
    NOT_FOUND,
    NOT_SIGNED_IN,
    OVER_A_LIMIT,
    TOKEN_NEEDED,
    Services,
    Shared,
    SignedIn,
    Token,
    need_person,
)
from depthmap.sharing import (
    CODE_DAYS,
    ENDED_DAYS,
    AcceptRequest,
    AgendaReply,
    AgendaRequest,
    ClientPage,
    ClientRow,
    Demo,
    EndedByTherapist,
    EndedShare,
    Invitation,
    InvitationOut,
    InvitationRequest,
    MySharing,
    NewInvitation,
    OpenInvitation,
    ReleaseRequest,
    Sessions,
    SessionsRequest,
    Share,
    ShareOut,
    ShareRequest,
    SortRequest,
    choices,
    client_page,
    client_row,
    invitation_out,
    may_share,
    share_out,
    shown_entries,
    stopped_row,
    themes_on,
    uncovered,
    view_out,
)
from depthmap.store import PersonGone

router = APIRouter()

# for one client
MAX_SHARES = 10
# for one therapist, not accepted yet
MAX_INVITATIONS = 20
# the newest rows of the log that GET /me/sharing gives
MAX_VIEWS = 100
# a page that reads itself again in this time is still the same opening, for the log
ONE_OPENING = timedelta(hours=12)
# how often a page is read again because the client changed something meanwhile
READS = 3
# why an agenda line can go unchecked. Each of these means that no model read it
UNCHECKED = (NotChecked, ProviderError, DailyLimitReached, BudgetReached)

ShareId = Annotated[str, BeforeValidator(storable)]


def need_therapist(person: SignedIn, s: Shared) -> Person:
    if person.role != "therapist":
        raise Refused("not_a_therapist")
    # an account made while the setting was on reads nothing once it is off again
    if not (person.made_up_name or s.settings.sharing):
        raise Refused("sharing_off")
    return person


Therapist = Annotated[Person, Depends(need_therapist)]


def may_accept(person: Person, s: Services) -> bool:
    # a guest cannot sign in again, so nobody could tell who the therapist is reading about
    real = s.settings.sharing and person.username
    return person.role == "client" and bool(person.made_up_name or real)


def answers(person_id: str, s: Services) -> tuple[list[Entry], list[ThemeAction]]:
    return s.repo.list(person_id, limit=None, analyzed=True), s.repo.list_actions(person_id)


def own_share(share_id: str, person: Person, s: Services) -> Share:
    # looked for among the person's own, so no id can reach someone else's
    for share in s.repo.list_shares(person.id):
        if share.id == share_id:
            return share
    raise HTTPException(404, "share not found")


def own_client(share_id: str, therapist: Person, s: Services) -> Share:
    for share in s.repo.list_clients(therapist.id):
        if share.id == share_id:
            return share
    # the same reply for a share that never was, was taken back or is someone else's
    raise HTTPException(404, "client not found")


def ended_shares(person: Person, s: Services) -> list[EndedShare]:
    """The ended shares of this person that the other one is still told about."""
    first = datetime.now(UTC) - timedelta(days=ENDED_DAYS)
    found = s.repo.list_ended(person.id)
    if any(each.ended_at < first for each in found):
        s.repo.forget_ended(first)
    return [each for each in found if each.ended_at >= first]


def my_sharing(person: Person, s: Services) -> MySharing:
    entries, actions = answers(person.id, s)
    today = datetime.now(UTC).date()
    return MySharing(
        allowed=may_accept(person, s),
        choices=choices(entries, actions, s.pipeline.codebook),
        shares=[
            share_out(share, entries, actions, today) for share in s.repo.list_shares(person.id)
        ],
        ended=[
            EndedByTherapist(therapist=each.therapist_name, ended_at=each.ended_at)
            for each in ended_shares(person, s)
            if each.ended_by == "therapist" and each.client_id == person.id
        ],
        views=[view_out(view) for view in s.repo.list_views(person.id, MAX_VIEWS)],
    )


def read_page(share: Share, s: Services) -> ClientPage:
    with s.drawing_map:
        entries, actions = answers(share.client_id, s)
        return client_page(share, entries, actions, s.pipeline.codebook, s.bank)


def open_invitation(code: str, person_made_up: bool | None, s: Services) -> Invitation:
    """The invitation with this code. person_made_up is None when nobody has signed in."""
    invitation = s.repo.find_invitation(token_hash(code.strip()))
    usable = invitation and datetime.now(UTC) - invitation.created_at < timedelta(days=CODE_DAYS)
    if usable:
        made_up_client = person_made_up
        if made_up_client is None:
            made_up_client = invitation.therapist_made_up
        usable = may_share(made_up_client, invitation.therapist_made_up, s.settings.sharing)
    # one reply for every reason, so a guess learns nothing about a code
    if not usable:
        raise Refused("wrong_invitation")
    return invitation


# the client


# an invitation is read before there is an account, so the page can say who asks and for what
@router.get("/invitations/{code}", responses=NOT_FOUND | OVER_A_LIMIT)
def get_invitation(
    code: Annotated[str, BeforeValidator(storable)], request: Request, s: Shared
) -> OpenInvitation:
    s.accounts.count_try(s.address(request))
    invitation = open_invitation(code, None, s)
    return OpenInvitation(
        therapist=invitation.therapist_name,
        made_up=invitation.therapist_made_up,
        emergency=invitation.emergency,
        expires_at=invitation_out(invitation).expires_at,
    )


@router.post(
    "/me/therapist",
    status_code=201,
    responses=TOKEN_NEEDED | NOT_ALLOWED | CONFLICT | OVER_A_LIMIT,
)
def accept_invitation(
    body: AcceptRequest, request: Request, person: SignedIn, s: Shared
) -> ShareOut:
    """Accept an invitation. Its code works once, and nothing is shared yet."""
    if not may_accept(person, s):
        raise Refused("name_needed" if person.is_guest and s.settings.sharing else "sharing_off")
    s.accounts.count_try(s.address(request))
    invitation = open_invitation(body.code, bool(person.made_up_name), s)
    if len(s.repo.list_shares(person.id)) >= MAX_SHARES:
        raise HTTPException(409, f"a person takes {MAX_SHARES} shares and has them")
    now = datetime.now(UTC)
    share = Share(
        id=secrets.token_hex(16),
        client_id=person.id,
        therapist_id=invitation.therapist_id,
        emergency=invitation.emergency,
        consent_version=body.consent_version,
        created_at=now,
        therapist_name=invitation.therapist_name,
    )
    try:
        accepted = s.repo.accept_invitation(invitation.id, share)
    except PersonGone:
        # the therapist's account was deleted at this moment
        accepted = False
    if not accepted:
        raise Refused("wrong_invitation")
    return share_out(share, *answers(person.id, s), now.date())


@router.get("/me/sharing", responses=NOT_SIGNED_IN)
def get_sharing(person: SignedIn, s: Shared) -> MySharing:
    return my_sharing(person, s)


@router.put("/me/shares/{share_id}", responses=TOKEN_NEEDED | OVER_A_LIMIT)
def change_share(
    share_id: ShareId, body: ShareRequest, request: Request, person: SignedIn, s: Shared
) -> ShareOut:
    """Choose the themes. That alone shows no answer: each one is shared on its own."""
    s.count(s.small_writes, request, "changes")
    share = own_share(share_id, person, s)
    entries, actions = answers(person.id, s)
    known = {choice.id for choice in choices(entries, actions, s.pipeline.codebook)}
    # one that is shared already can have gone from the last answer that had it
    if not set(body.themes) <= known | set(share.themes):
        raise HTTPException(422, "a theme that is on none of your answers")
    s.repo.set_share_themes(share.id, body.themes)
    changed = share.model_copy(update={"themes": body.themes})
    return share_out(changed, entries, actions, datetime.now(UTC).date())


@router.put("/me/shares/{share_id}/answers", responses=TOKEN_NEEDED | CONFLICT | OVER_A_LIMIT)
def release_answer(
    share_id: ShareId, body: ReleaseRequest, request: Request, person: SignedIn, s: Shared
) -> ShareOut:
    """Let the therapist of this share see one answer, or take that back."""
    s.count(s.small_writes, request, "changes")
    share = own_share(share_id, person, s)
    entry = s.own_entry(body.entry_id, person)
    entries, actions = answers(person.id, s)
    released = {*share.released, entry.id} if body.released else {*share.released} - {entry.id}
    changed = share.model_copy(update={"released": sorted(released)})
    shown = {each.id for each in shown_entries(changed, entries, actions)}
    if body.released and entry.id not in shown:
        unshared = themes_on(entries, actions).get(entry.id, set()) - set(share.themes)
        # the other reasons: it was flagged, no theme was found in it, or it answers a question
        # about an answer that the therapist does not see
        raise Refused("theme_not_shared" if unshared else "not_shareable")
    s.repo.release_answer(share.id, entry.id, body.released)
    return share_out(changed, entries, actions, datetime.now(UTC).date())


@router.put("/entries/{entry_id}/themes", responses=TOKEN_NEEDED | CONFLICT | OVER_A_LIMIT)
def sort_answer(
    entry_id: ShareId, body: SortRequest, request: Request, person: SignedIn, s: Shared
) -> MySharing:
    """Give one of your answers other themes than the model did, or none. What the model found is
    kept beside them. An answer that only comes in sight of a therapist through this stays hidden:
    its sharing is taken back."""
    s.count(s.small_writes, request, "changes")
    entry = s.own_entry(entry_id, person)
    entries, actions = answers(person.id, s)
    if entry.analysis is None:
        raise Refused("not_shareable")
    as_found = entry.model_copy(update={"own_themes": None})
    found = themes_on([as_found], actions)[entry.id]
    themes = None if body.themes is None or set(body.themes) == found else body.themes
    codes = {code.id for code in s.pipeline.codebook.codes}
    if not set(themes or ()) <= codes | found:
        raise HTTPException(422, "a theme that is not in the list")
    taken_back = [
        (share.id, answer_id)
        for share in s.repo.list_shares(person.id)
        for answer_id in uncovered(share, entries, actions, entry.id, themes)
    ]
    s.repo.sort_answer(entry.id, themes, taken_back)
    return my_sharing(person, s)


@router.put("/me/shares/{share_id}/agenda", responses=TOKEN_NEEDED | OVER_A_LIMIT | BUSY)
def set_agenda(
    share_id: ShareId, body: AgendaRequest, request: Request, token: Token, s: Shared
) -> AgendaReply:
    """Send the therapist a line about what to talk about. It is checked for danger first."""
    person = need_person(token, s)
    share = own_share(share_id, person, s)
    now = datetime.now(UTC)
    if body.text is None:
        s.count(s.small_writes, request, "changes")
        s.repo.set_agenda(share.id, None, now)
        return AgendaReply(
            sent=False, reason="cleared", agenda=None, agenda_at=None, unsent_agenda_at=None
        )
    lines = s.pipeline.crisis_lines
    try:
        flagged = check_line(body.text, request, token, person, s)
    except UNCHECKED:
        # an earlier line was checked when it was sent, so it stays
        return AgendaReply(
            sent=False,
            reason="not_checked",
            agenda=share.agenda,
            agenda_at=share.agenda_at,
            unsent_agenda_at=share.unsent_agenda_at,
            lines=lines,
        )
    except FlaggedNotStored:
        s.repo.hold_agenda_back(share.id, now)
        raise
    if flagged:
        # an older line would read as if it were what the client wants to talk about now
        s.repo.hold_agenda_back(share.id, now)
        return AgendaReply(
            sent=False,
            reason="flagged",
            agenda=None,
            agenda_at=None,
            unsent_agenda_at=now,
            safe_response=s.pipeline_for(person).fixed_reply(share.emergency),
            lines=lines,
        )
    # the check can take seconds, and the client may have stopped sharing meanwhile
    if not s.repo.set_agenda(share.id, body.text, now):
        raise HTTPException(404, "share not found")
    return AgendaReply(
        sent=True, reason="sent", agenda=body.text, agenda_at=now, unsent_agenda_at=None
    )


def check_line(text: str, request: Request, token: Token, person: Person, s: Services) -> bool:
    """Whether the risk check flags an agenda line. It counts like an answer."""
    try:
        with place(text, token, s):
            count_text(request, text, person, s)
            count_in_example(text, person, s.demo_lines, s)
            return s.pipeline_for(person).check_line(text, person.id) is not None
    except HTTPException as error:
        # too busy, or too many texts from this address
        raise NotChecked from error


@router.delete("/me/shares/{share_id}", status_code=204, responses=TOKEN_NEEDED)
def delete_share(share_id: ShareId, person: SignedIn, s: Shared) -> None:
    """Stop sharing. The therapist's page of this client is gone at once, and for 30 days their list
    says that it was ended, without a reason."""
    s.repo.end_share(own_share(share_id, person, s).id, "client", datetime.now(UTC))


# not in the log: it is the person looking at their own answers
@router.get("/me/shares/{share_id}/preview", responses=TOKEN_NEEDED)
def preview_share(share_id: ShareId, person: SignedIn, s: Shared) -> ClientPage:
    """What the therapist of this share gets, word for word."""
    return read_page(own_share(share_id, person, s), s)


# the therapist


@router.get("/therapist/invitations", responses=NOT_SIGNED_IN | NOT_ALLOWED)
def list_invitations(person: Therapist, s: Shared) -> list[InvitationOut]:
    """The invitations nobody has accepted."""
    return [invitation_out(each) for each in s.repo.list_invitations(person.id)]


@router.post(
    "/therapist/invitations",
    status_code=201,
    responses=NOT_SIGNED_IN | NOT_ALLOWED | CONFLICT | OVER_A_LIMIT,
)
def add_invitation(
    body: InvitationRequest, request: Request, person: Therapist, s: Shared
) -> NewInvitation:
    s.count(s.small_writes, request, "changes")
    now = datetime.now(UTC)
    kept = 0
    for each in s.repo.list_invitations(person.id):
        if now - each.created_at < timedelta(days=CODE_DAYS):
            kept += 1
        else:
            s.repo.delete_invitation(person.id, each.id)
    if kept >= MAX_INVITATIONS:
        raise HTTPException(409, f"{MAX_INVITATIONS} invitations are open, delete one first")
    code = secrets.token_urlsafe(9)
    invitation = Invitation(
        id=secrets.token_hex(16),
        therapist_id=person.id,
        code_hash=token_hash(code),
        emergency=body.emergency,
        created_at=now,
    )
    s.repo.add_invitation(invitation)
    return NewInvitation(**invitation_out(invitation).model_dump(), code=code)


@router.delete(
    "/therapist/invitations/{invitation_id}",
    status_code=204,
    responses=TOKEN_NEEDED | NOT_ALLOWED,
)
def delete_invitation(invitation_id: ShareId, person: Therapist, s: Shared) -> None:
    if not s.repo.delete_invitation(person.id, invitation_id):
        raise HTTPException(404, "invitation not found")


# not in the log: it has counts and dates, and no answer
@router.get("/therapist/clients", responses=NOT_SIGNED_IN | NOT_ALLOWED)
def list_clients(person: Therapist, s: Shared) -> list[ClientRow]:
    rows = [client_row(read_page(share, s)) for share in s.repo.list_clients(person.id)]
    return rows + [
        stopped_row(each)
        for each in ended_shares(person, s)
        if each.ended_by == "client" and each.therapist_id == person.id
    ]


@router.get(
    "/therapist/clients/{share_id}",
    responses=TOKEN_NEEDED | NOT_ALLOWED | OVER_A_LIMIT,
)
def get_client(
    share_id: ShareId, request: Request, person: Therapist, s: Shared, is_open: bool = False
) -> ClientPage:
    """A client's page, and a new line in the log that the client can read.

    With is_open the page is on the screen already and only reads what changed. That is one opening
    and one line, for up to 12 hours.
    """
    s.count(s.small_writes, request, "reads")
    now = datetime.now(UTC)
    opened_since = now - ONE_OPENING if is_open else None
    for _ in range(READS):
        # written to the client's log before any of their answers is read
        share = s.repo.view_share(share_id, person.id, now, opened_since)
        if share is None:
            raise HTTPException(404, "client not found")
        found = read_page(share, s)
        # the read can wait its turn for seconds, and the client may have changed the share or
        # taken it back meanwhile. What was read then is more than they share now
        held = own_client(share.id, person, s)
        if set(held.themes) == set(share.themes) and set(held.released) == set(share.released):
            return found
        opened_since = now - ONE_OPENING
    raise Refused("service_unavailable")


@router.put(
    "/therapist/clients/{share_id}",
    responses=TOKEN_NEEDED | NOT_ALLOWED | OVER_A_LIMIT,
)
def set_sessions(
    share_id: ShareId, body: SessionsRequest, request: Request, person: Therapist, s: Shared
) -> Sessions:
    """Enter the dates of the sessions and what was agreed. The client can read all three."""
    s.count(s.small_writes, request, "changes")
    share = own_client(share_id, person, s)
    now = datetime.now(UTC)
    typed = body.model_dump(exclude_unset=True)
    # a day's room for a therapist who is ahead of UTC
    if (typed.get("last_session_on") or date.min) > now.date() + timedelta(days=1):
        raise HTTPException(422, "the last session is in the future")
    if "agreed" in typed and typed["agreed"] != share.agreed:
        typed["agreed_at"] = now if typed["agreed"] else None
    s.repo.set_sessions(share.model_copy(update=typed))
    page = read_page(own_client(share_id, person, s), s)
    return Sessions(**page.model_dump(include=Sessions.model_fields.keys()))


@router.delete(
    "/therapist/clients/{share_id}",
    status_code=204,
    responses=TOKEN_NEEDED | NOT_ALLOWED,
)
def drop_client(share_id: ShareId, person: Therapist, s: Shared) -> None:
    """Stop getting answers. The client keeps them all and is told who ended it, and when."""
    s.repo.end_share(own_client(share_id, person, s).id, "therapist", datetime.now(UTC))


@router.post("/demo", status_code=201, responses=OVER_A_LIMIT | BUSY)
def make_demo(request: Request, s: Shared) -> Demo:
    """A made-up therapist and made-up clients of this visitor's own, for a day."""
    s.count(s.demo_limiter, request, "examples")
    now = datetime.now(UTC)
    if s.repo.delete_made_up(now - timedelta(hours=made_up.DEMO_HOURS)) >= made_up.MAX_DEMOS:
        raise Refused("service_unavailable")
    made = made_up.build(now)
    s.repo.add_made_up(made.people, made.sessions, made.entries, made.actions, made.shares)
    return made.demo
