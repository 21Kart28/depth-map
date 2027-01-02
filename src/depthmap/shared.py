"""What the routes share: the services built once in create_app, and who is asking."""

import logging
from dataclasses import dataclass, field
from functools import cache
from threading import Lock
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from depthmap.accounts import Accounts, Refused
from depthmap.config import Settings
from depthmap.limits import WINDOW_SECONDS, RateLimiter, client_key
from depthmap.models import Entry, ErrorResponse, HealthResponse, Person, SignedInMe
from depthmap.pipeline import Pipeline
from depthmap.questions import QuestionBank
from depthmap.sharing import Share
from depthmap.store import Repository

logger = logging.getLogger(__name__)

NOT_FOUND = {404: {"model": ErrorResponse}}
ANALYSIS_FAILED = {502: {"model": ErrorResponse}}
OVER_A_LIMIT = {429: {"model": ErrorResponse}}
BUSY = {503: {"model": ErrorResponse}}
NOT_SIGNED_IN = {401: {"model": ErrorResponse}}
TOKEN_NEEDED = NOT_SIGNED_IN | NOT_FOUND
WRONG_INVITE_CODE = {403: {"model": ErrorResponse}}
NOT_ALLOWED = {403: {"model": ErrorResponse}}
CONFLICT = {409: {"model": ErrorResponse}}


# once per process, or it would fill the log
@cache
def warn_about_missing(header: str) -> None:
    logger.warning("a request came without %s, so it shares one limit with all like it", header)


@dataclass
class Services:
    settings: Settings
    repo: Repository
    bank: QuestionBank
    pipeline: Pipeline
    # what someone without the invite code gets: the same one when no code is set
    guest_pipeline: Pipeline
    accounts: Accounts
    health: HealthResponse
    # answers and questions about them, in ten minutes
    limiter: RateLimiter
    # answers that may reach the model, in a day
    day_limiter: RateLimiter
    # Map changes and feedback, which reach no model and must not use up the answers
    small_writes: RateLimiter
    # what a visitor writes as a made-up person: the same model, with half of its budget
    example_pipeline: Pipeline
    # sets of made-up people for the example, and what is written in one set
    demo_limiter: RateLimiter
    demo_answers: RateLimiter
    demo_lines: RateLimiter
    # half the threads stay free of model calls, so the crisis lines never wait for one
    model_places: int
    # who waits for the model, with which text
    being_read: set[tuple[str, str]] = field(default_factory=set)
    # two requests in two worker threads could both take the last place
    taking_place: Lock = field(default_factory=Lock)
    # one at a time: 40 large Maps at once took more memory than the small host has
    drawing_map: Lock = field(default_factory=Lock)

    def pipeline_for(self, person: Person) -> Pipeline:
        if person.made_up_name:
            return self.example_pipeline
        return self.pipeline if person.invited else self.guest_pipeline

    def about(self, person: Person) -> dict:
        return {
            "username": person.username,
            "role": person.role,
            "made_up_name": person.made_up_name,
            "name": person.name,
            "provider": self.pipeline_for(person).provider.name,
            "risk_check": self.pipeline_for(person).risk_reader,
            "answers": self.repo.count_entries(person.id),
            "has_therapist": self.share_of(person) is not None,
            "was_client": person.was_client,
        }

    def entered(self, person: Person, token: str, visitor: Person | None) -> SignedInMe:
        """The reply to a sign-in by someone who was this visitor until now."""
        # a guest who signs in to an older account leaves answers behind. The page asks about them
        left = visitor and visitor.is_guest and visitor.id != person.id
        guest_answers = self.repo.count_entries(visitor.id) if left else 0
        return SignedInMe(**self.about(person), token=token, guest_answers=guest_answers)

    def has_address(self, request: Request) -> bool:
        header = self.settings.client_ip_header
        return not header or header in request.headers

    def address(self, request: Request) -> str:
        host = request.client.host
        header = self.settings.client_ip_header
        if not self.has_address(request):
            warn_about_missing(header)
        elif header:
            host = request.headers[header]
        return client_key(host)

    def count(self, limit: RateLimiter, request: Request, what: str) -> None:
        """Take one place in a limit for the address a request came from, or answer 429."""
        if not limit.allow(self.address(request)):
            wait = {"Retry-After": str(WINDOW_SECONDS)}
            raise HTTPException(429, f"too many {what}, try again in 10 minutes", wait)

    def share_of(self, person: Person) -> Share | None:
        """The newest share of someone who accepted an invitation, and None for everyone else."""
        shares = self.repo.list_shares(person.id)
        return shares[-1] if shares else None

    def is_client(self, person: Person) -> bool:
        """Whether someone answers for a therapist, so that no model writes back to them."""
        return bool(person.made_up_name or self.share_of(person))

    def own_entry(self, entry_id: str, person: Person) -> Entry:
        entry = self.repo.get(entry_id)
        # the same reply for both, so nobody learns which ids exist
        if entry is None or entry.client_id != person.id:
            raise HTTPException(404, "entry not found")
        return entry


def services(request: Request) -> Services:
    return request.app.state.services


# reads the token from the Authorization header, and gives /docs its Authorize button
Token = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]
Shared = Annotated[Services, Depends(services)]


def find_person(token: Token, s: Shared) -> Person | None:
    return s.accounts.find(token.credentials) if token else None


def need_person(token: Token, s: Shared) -> Person:
    person = find_person(token, s)
    if person is None:
        raise Refused("not_signed_in")
    return person


Visitor = Annotated[Person | None, Depends(find_person)]
SignedIn = Annotated[Person, Depends(need_person)]
