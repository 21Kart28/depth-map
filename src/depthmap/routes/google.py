"""Sign in with Google. api.py adds these routes only when the settings for it are there."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from depthmap.models import SignedInMe
from depthmap.shared import (
    BUSY,
    CONFLICT,
    NOT_ALLOWED,
    NOT_SIGNED_IN,
    OVER_A_LIMIT,
    Shared,
    SignedIn,
    Token,
    Visitor,
)

router = APIRouter()


class GoogleCode(BaseModel):
    """What the page has when Google sends the person back to it."""

    code: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    # RFC 7636: 43 to 128 of these characters
    verifier: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._~-]{43,128}$")]


class GoogleCodeAndPassword(GoogleCode):
    password: Annotated[str, StringConstraints(max_length=200)]


class WaysIn(BaseModel):
    google: bool
    password: bool


def from_the_page(request: Request, s: Shared) -> None:
    # the address Google sends people back to is this one, so a code from elsewhere cannot work
    if request.headers.get("origin") != s.settings.page:
        raise HTTPException(403, "this can only be used from the page")


FROM_THE_PAGE = [Depends(from_the_page)]


@router.post(
    "/sessions/google",
    status_code=201,
    responses=NOT_ALLOWED | CONFLICT | OVER_A_LIMIT | BUSY,
    dependencies=FROM_THE_PAGE,
)
def google_sign_in(body: GoogleCode, request: Request, visitor: Visitor, s: Shared) -> SignedInMe:
    person, token = s.accounts.google_sign_in(body.code, body.verifier, s.address(request), visitor)
    return s.entered(person, token, visitor)


@router.get("/me/google", responses=NOT_SIGNED_IN)
def ways_in(person: SignedIn, s: Shared) -> WaysIn:
    return WaysIn(google=s.accounts.has_google(person), password=bool(person.password_hash))


@router.post(
    "/me/google",
    status_code=204,
    responses=NOT_SIGNED_IN | NOT_ALLOWED | CONFLICT | OVER_A_LIMIT | BUSY,
    dependencies=FROM_THE_PAGE,
)
def add_google(body: GoogleCodeAndPassword, request: Request, person: SignedIn, s: Shared) -> None:
    s.accounts.add_google(body.code, body.verifier, s.address(request), person, body.password)


@router.delete("/me/google", status_code=204, responses=NOT_SIGNED_IN | CONFLICT)
def remove_google(token: Token, person: SignedIn, s: Shared) -> None:
    s.accounts.remove_google(person, token.credentials)
