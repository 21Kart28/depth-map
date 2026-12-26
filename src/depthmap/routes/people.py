"""Guests, accounts, sessions, and what a person can do with their own data."""

from fastapi import APIRouter, Request

from depthmap.map import Export
from depthmap.models import (
    AccountRequest,
    GuestRequest,
    InviteRequest,
    Me,
    NewMe,
    SignInRequest,
)
from depthmap.shared import (
    BUSY,
    CONFLICT,
    NOT_SIGNED_IN,
    OVER_A_LIMIT,
    WRONG_INVITE_CODE,
    Shared,
    SignedIn,
    Token,
    Visitor,
)

router = APIRouter()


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
def sign_in(body: SignInRequest, request: Request, s: Shared) -> NewMe:
    person, token = s.accounts.sign_in(body, s.address(request))
    return NewMe(**s.about(person), token=token)


@router.delete("/sessions", status_code=204, responses=NOT_SIGNED_IN)
def sign_out(token: Token, person: SignedIn, s: Shared) -> None:
    s.accounts.sign_out(token.credentials)


@router.get("/me", responses=NOT_SIGNED_IN)
def get_me(person: SignedIn, s: Shared) -> Me:
    return Me(**s.about(person))


@router.post("/me/invite", responses=NOT_SIGNED_IN | WRONG_INVITE_CODE | OVER_A_LIMIT)
def use_invite_code(body: InviteRequest, request: Request, person: SignedIn, s: Shared) -> Me:
    return Me(**s.about(s.accounts.invite(person, body.invite_code, s.address(request))))


@router.get("/me/export", responses=NOT_SIGNED_IN)
def export(person: SignedIn, s: Shared) -> Export:
    return Export(
        username=person.username,
        created_at=person.created_at,
        entries=s.repo.list(person.id, limit=None),
        theme_actions=s.repo.list_actions(person.id),
        feedback=s.repo.list_feedback(person.id),
    )


@router.delete("/me/answers", status_code=204, responses=NOT_SIGNED_IN)
def delete_answers(person: SignedIn, s: Shared) -> None:
    s.repo.delete_answers(person.id)


@router.delete("/me", status_code=204, responses=NOT_SIGNED_IN)
def delete_me(person: SignedIn, s: Shared) -> None:
    s.repo.delete_person(person.id)
