"""Guests, accounts, sessions, and what a person can do with their own data."""

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from depthmap.accounts import Refused
from depthmap.map import ThemeAction
from depthmap.models import (
    AccountRequest,
    Entry,
    Feedback,
    GuestRequest,
    GuestToken,
    InviteRequest,
    Me,
    NameRequest,
    NewMe,
    Person,
    SignedInMe,
    SignInRequest,
)
from depthmap.shared import (
    BUSY,
    CONFLICT,
    NOT_ALLOWED,
    NOT_SIGNED_IN,
    OVER_A_LIMIT,
    TOKEN_NEEDED,
    WRONG_INVITE_CODE,
    Shared,
    SignedIn,
    Token,
    Visitor,
)
from depthmap.sharing import ShareOut, ViewOut, share_out, view_out

router = APIRouter()


class Export(BaseModel):
    """Body of GET /me/export."""

    username: str | None
    name: str | None
    created_at: datetime
    # whether a Google account opens this one too. The number it is found by is not in here
    google_sign_in: bool
    entries: list[Entry]
    theme_actions: list[ThemeAction]
    feedback: list[Feedback]
    # what the person shares, and every time a therapist looked at it. A therapist's own export
    # has neither: nothing of a client is in it
    shares: list[ShareOut]
    views: list[ViewOut]


def not_made_up(person: Person) -> None:
    # a made-up therapist who is deleted is no longer counted, while the clients stay until
    # the set is a day old
    if person.made_up_name:
        raise Refused("made_up")


@router.post("/guests", status_code=201)
def add_guest(body: GuestRequest, s: Shared) -> NewMe:
    person, token = s.accounts.make_guest(body.smoke)
    return NewMe(**s.about(person), token=token)


@router.post(
    "/accounts",
    status_code=201,
    responses=WRONG_INVITE_CODE | CONFLICT | OVER_A_LIMIT | BUSY,
)
def add_account(body: AccountRequest, request: Request, visitor: Visitor, s: Shared) -> NewMe:
    person, token = s.accounts.make_account(body, s.address(request), visitor)
    return NewMe(**s.about(person), token=token)


@router.post("/sessions", status_code=201, responses=NOT_SIGNED_IN | OVER_A_LIMIT | BUSY)
def sign_in(body: SignInRequest, request: Request, visitor: Visitor, s: Shared) -> SignedInMe:
    person, token = s.accounts.sign_in(body, s.address(request))
    return s.entered(person, token, visitor)


@router.delete("/sessions", status_code=204, responses=NOT_SIGNED_IN)
def sign_out(token: Token, person: SignedIn, s: Shared) -> None:
    s.accounts.sign_out(token.credentials)


@router.get("/me", responses=NOT_SIGNED_IN)
def get_me(person: SignedIn, s: Shared) -> Me:
    return Me(**s.about(person))


@router.put("/me/name", responses=NOT_SIGNED_IN | NOT_ALLOWED | OVER_A_LIMIT)
def set_name(body: NameRequest, request: Request, person: SignedIn, s: Shared) -> Me:
    """The name a client or a therapist sees. The one to sign in with stays."""
    not_made_up(person)
    s.count(s.small_writes, request, "changes")
    s.repo.rename(person.id, body.name)
    return Me(**s.about(person.model_copy(update={"name": body.name})))


@router.post("/me/invite", responses=NOT_SIGNED_IN | WRONG_INVITE_CODE | OVER_A_LIMIT)
def use_invite_code(body: InviteRequest, request: Request, person: SignedIn, s: Shared) -> Me:
    return Me(**s.about(s.accounts.invite(person, body.invite_code, s.address(request))))


@router.post("/me/guest", status_code=204, responses=TOKEN_NEEDED | NOT_ALLOWED | OVER_A_LIMIT)
def take_over_guest(body: GuestToken, request: Request, person: SignedIn, s: Shared) -> None:
    """Move what a guest wrote into this account. The guest is gone afterwards."""
    s.count(s.small_writes, request, "changes")
    if not s.accounts.take_over_guest(person, body.guest_token):
        raise HTTPException(404, "guest not found")


@router.get("/me/export", responses=NOT_SIGNED_IN)
def export(person: SignedIn, s: Shared) -> Export:
    entries, actions = s.repo.list(person.id, limit=None), s.repo.list_actions(person.id)
    today = datetime.now(UTC).date()
    return Export(
        username=person.username,
        name=person.name,
        created_at=person.created_at,
        google_sign_in=s.accounts.has_google(person),
        entries=entries,
        theme_actions=actions,
        feedback=s.repo.list_feedback(person.id),
        shares=[
            share_out(share, entries, actions, today) for share in s.repo.list_shares(person.id)
        ],
        views=[view_out(view) for view in s.repo.list_views(person.id, limit=None)],
    )


@router.delete("/me/answers", status_code=204, responses=NOT_SIGNED_IN | NOT_ALLOWED)
def delete_answers(person: SignedIn, s: Shared) -> None:
    not_made_up(person)
    s.repo.delete_answers(person.id)


@router.delete("/me", status_code=204, responses=NOT_SIGNED_IN | NOT_ALLOWED)
def delete_me(person: SignedIn, s: Shared) -> None:
    not_made_up(person)
    s.repo.delete_person(person.id)
