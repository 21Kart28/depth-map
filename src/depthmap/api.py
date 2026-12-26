import logging
import os
import secrets
import sqlite3
import traceback
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import replace
from functools import cache
from http import HTTPStatus
from threading import BoundedSemaphore, Lock
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.body_limit import RequestBodyLimitMiddleware

from depthmap import __version__
from depthmap.accounts import Accounts, Refused
from depthmap.analysis import AnalysisParseError, AnalysisValidationError, problem_text
from depthmap.ask import NoAnswer
from depthmap.config import Settings
from depthmap.docs import add_docs_page
from depthmap.limits import WINDOW_SECONDS, RateLimiter, client_key
from depthmap.map import Export, MapResponse, ThemeAction, ThemeActionRequest, compute
from depthmap.models import (
    NOBODY,
    AccountRequest,
    AdminStats,
    AskReply,
    AskRequest,
    CreateEntryRequest,
    Entry,
    ErrorResponse,
    Feedback,
    FeedbackRequest,
    GuestRequest,
    HealthResponse,
    InviteRequest,
    Me,
    NewMe,
    Person,
    Question,
    QuestionV2,
    SignInRequest,
    Usage,
)
from depthmap.pipeline import (
    BudgetReached,
    DailyLimitReached,
    FlaggedNotStored,
    Pipeline,
    QuestionGone,
)
from depthmap.providers import (
    EmbeddingProvider,
    FakeProvider,
    LLMProvider,
    ProviderError,
    ProviderRefusal,
    get_embedding_provider,
    get_provider,
)
from depthmap.questions import load_bank
from depthmap.safety import SafeResponse
from depthmap.store import NameTaken, OldSchemaError, PersonGone, Repository, get_repository
from depthmap.trace import summarize

logger = logging.getLogger(__name__)

DESCRIPTION = (
    "Depth Map asks one reflective question at a time and stores each answer with an analysis "
    "of it: themes picked from a fixed codebook, tone, a short reflection and a follow-up "
    "question. GET /map lists the themes that keep coming back. POST /guests gives a token, which "
    "every route with someone's answers needs."
)

NOT_FOUND = {404: {"model": ErrorResponse}}
ANALYSIS_FAILED = {502: {"model": ErrorResponse}}
OVER_A_LIMIT = {429: {"model": ErrorResponse}}
BUSY = {503: {"model": ErrorResponse}}
NOT_SIGNED_IN = {401: {"model": ErrorResponse}}
TOKEN_NEEDED = NOT_SIGNED_IN | NOT_FOUND
WRONG_INVITE_CODE = {403: {"model": ErrorResponse}}
CONFLICT = {409: {"model": ErrorResponse}}


# the longest answer allowed takes about 60,000 bytes when every letter is an emoji
MAX_BODY_BYTES = 100_000
# answers that may wait for the model at once
MODEL_PLACES = 20
# in a row. Every reply ends with a question, so without a limit it would never stop
MAX_FOLLOW_UPS = 2
# for one person. GET /map replays all of them, and 200,000 held everyone's Map up for seconds
MAX_ACTIONS = 1000


# reads the token from the Authorization header, and gives /docs its Authorize button
Token = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


# once per process, or it would fill the log
@cache
def warn_about_missing(header: str) -> None:
    logger.warning("a request came without %s, so it shares one limit with all like it", header)


def checker_for_guests(settings: Settings, provider: LLMProvider) -> dict:
    """The model that checks what guests write, and the dollars it may use in a month."""
    if provider.name == "anthropic" and not settings.anthropic_api_key:
        raise ValueError("DEPTHMAP_CHECK_EVERYONE needs ANTHROPIC_API_KEY")
    # without a budget strangers could spend without an end, and with one of 0 nothing is checked
    if provider.name == "anthropic" and not settings.monthly_budget:
        raise ValueError("DEPTHMAP_CHECK_EVERYONE needs DEPTHMAP_MONTHLY_BUDGET above 0")
    # half, so a flood of guests cannot use up what invited people have; a local model is free
    budget = settings.monthly_budget / 2 if provider.name == "anthropic" else None
    return {"checker": provider, "checker_budget": budget}


def create_app(
    settings: Settings | None = None,
    provider: LLMProvider | None = None,
    repo: Repository | None = None,
    embedder: EmbeddingProvider | None = None,
) -> FastAPI:
    """Build the API. Tests pass in a fake provider and a fresh repository."""
    settings = settings or Settings()
    logging.basicConfig(level=settings.log_level)
    if provider is None:
        provider = get_provider(settings)
    if repo is None:
        repo = get_repository(settings)
    if embedder is None:
        embedder = get_embedding_provider(settings)
    bank = load_bank(settings.question_bank)
    pipeline = guest_pipeline = Pipeline(settings, provider, embedder, repo)
    # the page would say a model checks answers while none does
    if settings.check_everyone and (provider.name == "fake" or not settings.risk_classifier):
        raise ValueError(
            "DEPTHMAP_CHECK_EVERYONE needs a real model: set DEPTHMAP_PROVIDER and leave "
            "DEPTHMAP_RISK_CLASSIFIER on"
        )
    if settings.invite_code:
        guest_pipeline = replace(
            pipeline, settings=settings.offline(), provider=FakeProvider(), embedder=None
        )
        if settings.check_everyone:
            guest_pipeline = replace(guest_pipeline, **checker_for_guests(settings, provider))
    accounts = Accounts(repo, settings.invite_code)
    limiter = RateLimiter(settings.rate_limit_client, settings.rate_limit_total)
    # for Map changes and feedback, which reach no model and must not use up the answers
    small_writes = RateLimiter(settings.rate_limit_client, settings.rate_limit_total)
    model_places = BoundedSemaphore(MODEL_PLACES)
    # one at a time: 40 large Maps at once took more memory than the small host has
    drawing_map = Lock()
    # the provider a visitor without an account gets, because the page tells them where their
    # answers go before they have a token
    healthy = HealthResponse(
        status="ok",
        version=__version__,
        provider=guest_pipeline.provider.name,
        risk_check=guest_pipeline.risk_reader,
        commit=os.environ.get("RENDER_GIT_COMMIT"),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # opening the database brings its tables up to date, and a migration that fails stops
        # the deploy here. A database that cannot be reached does not: the crisis lines need
        # none, and Neon may be waking up
        try:
            repo.ping()
        except psycopg.OperationalError as error:
            logger.warning("no database at start-up: %s", error)
        yield

    app = FastAPI(
        title="Depth Map API",
        version=__version__,
        description=DESCRIPTION,
        docs_url=None,
        lifespan=lifespan,
    )
    add_docs_page(app)

    def error_response(
        request: Request, status: int, error: str, detail: str, headers: dict | None = None
    ) -> JSONResponse:
        body = {"error": error, "detail": detail}
        # the fixed reply says the entry is saved, so it cannot go out with an error; the lines
        # in it can
        if getattr(request.state, "flagged", False):
            lines = {"emergency", "resources_intro", "resources"}
            body |= pipeline.safe_response.model_dump(include=lines)
        return JSONResponse(body, status, headers)

    # counts what arrives, for a request that does not say how long it is
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MAX_BODY_BYTES)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # the length limits in the models are checked only once the whole body is in memory
        if int(request.headers.get("content-length", 0)) > MAX_BODY_BYTES:
            return error_response(request, 413, "content_too_large", "the request is too large")
        try:
            return await call_next(request)
        except Exception as error:
            # caught here and not in an exception handler, after which uvicorn would log the
            # exception's text. That can hold what someone wrote, so only its type and place are
            # logged; a database that cannot be reached says why, and quotes no row
            down = isinstance(error, psycopg.OperationalError | sqlite3.OperationalError)
            logger.error(
                "unhandled %s %s\n%s",
                type(error).__name__,
                error if down else "",
                "".join(traceback.format_tb(error.__traceback__)),
            )
            return error_response(request, 500, "internal_error", "internal error")

    # added last, which puts it around the rest: a browser hides a reply without these headers
    # from the page
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    def find_person(token: Token) -> Person | None:
        return accounts.find(token.credentials) if token else None

    def need_person(token: Token) -> Person:
        person = find_person(token)
        if person is None:
            raise Refused("not_signed_in")
        return person

    Visitor = Annotated[Person | None, Depends(find_person)]
    SignedIn = Annotated[Person, Depends(need_person)]

    def pipeline_for(person: Person) -> Pipeline:
        return pipeline if person.invited else guest_pipeline

    def about(person: Person) -> dict:
        return {
            "username": person.username,
            "provider": pipeline_for(person).provider.name,
            "risk_check": pipeline_for(person).risk_reader,
            "answers": repo.count_entries(person.id),
        }

    def address(request: Request) -> str:
        host = request.client.host
        if settings.client_ip_header:
            if settings.client_ip_header not in request.headers:
                warn_about_missing(settings.client_ip_header)
            host = request.headers.get(settings.client_ip_header, host)
        return client_key(host)

    def count(limit: RateLimiter, request: Request, what: str) -> None:
        """Take one place in a limit for the address a request came from, or answer 429."""
        if not limit.allow(address(request)):
            wait = {"Retry-After": str(WINDOW_SECONDS)}
            raise HTTPException(429, f"too many {what}, try again in 10 minutes", wait)

    def own_entry(entry_id: str, person: Person) -> Entry:
        entry = repo.get(entry_id)
        # the same reply for both, so nobody learns which ids exist
        if entry is None or entry.client_id != person.id:
            raise HTTPException(404, "entry not found")
        return entry

    def follow_up_question(entry_id: str, person: Person) -> Question:
        """The question the model asked back about an entry, if it can still be answered."""
        entry = earlier = own_entry(entry_id, person)
        # the keyword program ends every reply with the same line, whatever the answer was
        shown = pipeline_for(person).may_be_shown(entry)
        if entry.analysis is None or entry.provider == "fake" or not shown:
            raise HTTPException(409, "this entry has no question to answer")
        in_a_row = 0
        while earlier and earlier.follow_up_to:
            in_a_row += 1
            earlier = repo.get(earlier.follow_up_to)
        if in_a_row >= MAX_FOLLOW_UPS:
            raise HTTPException(409, "no more follow-up questions here, take the next question")
        text = entry.analysis.follow_up_question
        return Question(id=entry.question_id, category="follow-up", text=text)

    @contextmanager
    def place(request: Request, text: str, token: Token):
        """Let one text of a signed-in person through to the model, or turn it away."""
        # someone the phrase lists flag gets the crisis lines however many answers came before.
        # Looked at before the token, so that an error on the way there has the lines too
        flagged = request.state.flagged = pipeline.phrase_lists_flag(text)
        person = need_person(token)
        # half the threads stay free of model calls, so the crisis lines never wait for one
        if not flagged and not model_places.acquire(blocking=False):
            raise HTTPException(503, "too busy, try again in a minute", {"Retry-After": "60"})
        try:
            # after the 503, so being told to come back does not use up a try. A flagged text
            # is counted too: the 429 carries the crisis lines, and nothing is stored
            count(limiter, request, "answers")
            yield person
        finally:
            if not flagged:
                model_places.release()

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException):
        name = HTTPStatus(error.status_code).phrase.lower().replace(" ", "_")
        return error_response(request, error.status_code, name, error.detail, error.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        problems = [problem_text(problem) for problem in error.errors()]
        return error_response(request, 422, "validation_error", "; ".join(problems))

    @app.exception_handler(ProviderError)
    async def provider_error(request: Request, error: ProviderError):
        # the provider's own words are for the log: they can name the account or its balance
        logger.error("%s", error)
        return error_response(request, 502, "provider_error", "the model did not answer")

    # the handler for the closest class wins, so a refusal lands here and not in provider_error
    @app.exception_handler(ProviderRefusal)
    async def provider_refusal(request: Request, error: ProviderRefusal):
        logger.error("%s", error)
        return error_response(request, 502, "provider_refusal", str(error))

    @app.exception_handler(AnalysisParseError)
    async def analysis_parse_error(request: Request, error: AnalysisParseError):
        logger.error("analysis failed validation twice: %s", error)
        return error_response(request, 502, "analysis_parse_error", str(error))

    @app.exception_handler(AnalysisValidationError)
    async def analysis_validation_error(request: Request, error: AnalysisValidationError):
        logger.error("analysis was rejected twice: %s", error)
        return error_response(request, 502, "analysis_validation_error", str(error))

    @app.exception_handler(NoAnswer)
    async def no_answer(request: Request, error: NoAnswer):
        logger.error("%s", error)
        return error_response(request, 502, "no_answer", str(error))

    @app.exception_handler(DailyLimitReached)
    async def daily_limit_reached(request: Request, error: DailyLimitReached):
        logger.warning("%s", error)
        return error_response(request, 429, "daily_limit_reached", str(error))

    @app.exception_handler(OldSchemaError)
    async def old_schema(request: Request, error: OldSchemaError):
        logger.error("%s", error)
        return error_response(request, 500, "old_schema", str(error))

    @app.exception_handler(BudgetReached)
    async def budget_reached(request: Request, error: BudgetReached):
        logger.warning("%s", error)
        return error_response(request, 429, "budget_reached", str(error))

    @app.exception_handler(QuestionGone)
    async def question_gone(request: Request, error: QuestionGone):
        return error_response(request, 404, "not_found", "entry not found")

    @app.exception_handler(FlaggedNotStored)
    async def flagged_not_stored(request: Request, error: FlaggedNotStored):
        logger.error("a flagged text was not stored: %s", type(error.__cause__).__name__)
        # the model may have flagged it, not the phrase lists
        request.state.flagged = True
        return error_response(request, 500, "not_stored", "this could not be saved")

    @app.exception_handler(Refused)
    async def refused(request: Request, error: Refused):
        wait = {"Retry-After": str(WINDOW_SECONDS)} if error.status_code == 429 else None
        return error_response(request, error.status_code, error.error, error.detail, wait)

    @app.exception_handler(NameTaken)
    async def name_taken(request: Request, error: NameTaken):
        return await refused(request, Refused("username_taken"))

    # they deleted themselves while the model was reading the answer
    @app.exception_handler(PersonGone)
    async def person_gone(request: Request, error: PersonGone):
        return await refused(request, Refused("not_signed_in"))

    # the routes are plain def, not async def, so FastAPI runs them in one of 40 worker threads
    # and a blocking model call does not hold up the others. /health waits for nothing, so it
    # is async and answers even when every thread is taken

    # Render calls this every few seconds, so it leaves the database alone: a query each time
    # would keep Neon awake and use up its free hours
    @app.get("/health")
    async def health() -> HealthResponse:
        return healthy

    # a wrong URL or a database that is down fails here and not on the first real request
    @app.get("/health/db")
    def database_health() -> HealthResponse:
        repo.ping()
        return healthy

    @app.get("/usage")
    def get_usage() -> Usage:
        return repo.usage()

    @app.get("/admin/stats", responses=TOKEN_NEEDED)
    def admin_stats(authorization: Annotated[str, Header()] = "") -> AdminStats:
        if not settings.admin_token:
            raise HTTPException(404, "no admin token is set")
        expected = f"Bearer {settings.admin_token.get_secret_value()}"
        # compared as bytes: compare_digest refuses a str with letters outside ASCII
        if not secrets.compare_digest(authorization.encode(), expected.encode()):
            raise HTTPException(401, "wrong admin token")
        usage, days = repo.usage(), repo.usage_by_day()
        return AdminStats(
            sessions=usage.sessions,
            answers=usage.answers,
            feedback=sum(day.feedback for day in days),
            days=days,
            model_calls=summarize(repo.list_model_calls(limit=2000)),
        )

    @app.post("/guests", status_code=201)
    def add_guest(body: GuestRequest) -> NewMe:
        person, token = accounts.make_guest(body.smoke)
        return NewMe(**about(person), token=token)

    @app.post(
        "/accounts",
        status_code=201,
        responses=WRONG_INVITE_CODE | CONFLICT | OVER_A_LIMIT | BUSY,
    )
    def add_account(body: AccountRequest, request: Request, visitor: Visitor) -> NewMe:
        person, token = accounts.make_account(body, address(request), visitor)
        return NewMe(**about(person), token=token)

    @app.post("/sessions", status_code=201, responses=NOT_SIGNED_IN | OVER_A_LIMIT | BUSY)
    def sign_in(body: SignInRequest, request: Request) -> NewMe:
        person, token = accounts.sign_in(body, address(request))
        return NewMe(**about(person), token=token)

    @app.delete("/sessions", status_code=204, responses=NOT_SIGNED_IN)
    def sign_out(token: Token, person: SignedIn) -> None:
        accounts.sign_out(token.credentials)

    @app.get("/me", responses=NOT_SIGNED_IN)
    def get_me(person: SignedIn) -> Me:
        return Me(**about(person))

    @app.post("/me/invite", responses=NOT_SIGNED_IN | WRONG_INVITE_CODE | OVER_A_LIMIT)
    def use_invite_code(body: InviteRequest, request: Request, person: SignedIn) -> Me:
        return Me(**about(accounts.invite(person, body.invite_code, address(request))))

    @app.get("/me/export", responses=NOT_SIGNED_IN)
    def export(person: SignedIn) -> Export:
        return Export(
            username=person.username,
            created_at=person.created_at,
            entries=repo.list(person.id, limit=None),
            theme_actions=repo.list_actions(person.id),
            feedback=repo.list_feedback(person.id),
        )

    @app.delete("/me/answers", status_code=204, responses=NOT_SIGNED_IN)
    def delete_answers(person: SignedIn) -> None:
        repo.delete_answers(person.id)

    @app.delete("/me", status_code=204, responses=NOT_SIGNED_IN)
    def delete_me(person: SignedIn) -> None:
        repo.delete_person(person.id)

    @app.get("/questions")
    def list_questions() -> list[Question] | list[QuestionV2]:
        return bank.questions

    # declared before /questions/{question_id}, or "next" would be read as an id
    @app.get("/questions/next")
    def next_question(visitor: Visitor) -> Question | QuestionV2:
        return bank.next(repo.question_history(visitor.id) if visitor else [])

    @app.get("/questions/{question_id}", responses=NOT_FOUND)
    def get_question(question_id: str) -> Question | QuestionV2:
        question = bank.get(question_id)
        if question is None:
            raise HTTPException(404, "question not found")
        return question

    @app.post(
        "/entries",
        status_code=201,
        responses=TOKEN_NEEDED | CONFLICT | ANALYSIS_FAILED | OVER_A_LIMIT | BUSY,
    )
    def create_entry(
        body: CreateEntryRequest, request: Request, token: Token
    ) -> Entry | SafeResponse:
        with place(request, body.response, token) as person:
            try:
                if body.follow_up_to is None:
                    question = get_question(body.question_id)
                else:
                    question = follow_up_question(body.follow_up_to, person)
            except HTTPException:
                # someone in danger gets the crisis lines whatever became of the question. Without
                # a check the refusal still stands: sending the answer again would not help
                with suppress(ProviderError, DailyLimitReached, BudgetReached):
                    if pipeline_for(person).flags(body.response, person.id):
                        request.state.flagged = True
                raise
            reply = pipeline_for(person).submit(
                question, body.response, person.id, body.follow_up_to
            )
        if isinstance(reply, Entry):
            logger.info("stored entry %s for question %s", reply.id, question.id)
        else:
            logger.info("an answer to question %s was flagged", question.id)
        return reply

    @app.post("/ask", responses=NOT_SIGNED_IN | ANALYSIS_FAILED | OVER_A_LIMIT | BUSY)
    def ask_about_entries(
        body: AskRequest, request: Request, token: Token
    ) -> AskReply | SafeResponse:
        with place(request, body.question, token) as person:
            return pipeline_for(person).ask(body.question, person.id)

    @app.get("/entries", responses=NOT_SIGNED_IN)
    def list_entries(
        person: SignedIn, limit: Annotated[int, Query(ge=1, le=100)] = 20
    ) -> list[Entry]:
        return repo.list(person.id, limit)

    @app.get("/entries/{entry_id}", responses=TOKEN_NEEDED)
    def get_entry(entry_id: str, person: SignedIn) -> Entry:
        return own_entry(entry_id, person)

    @app.get("/map", responses=NOT_SIGNED_IN)
    def get_map(person: SignedIn) -> MapResponse:
        with drawing_map:
            entries = repo.list(person.id, limit=None, analyzed=True)
            return compute(entries, repo.list_actions(person.id), pipeline.codebook, bank)

    @app.post("/map/actions", status_code=201, responses=NOT_SIGNED_IN | CONFLICT | OVER_A_LIMIT)
    def add_theme_action(
        body: ThemeActionRequest, request: Request, person: SignedIn
    ) -> ThemeAction:
        count(small_writes, request, "changes")
        if len(repo.list_actions(person.id)) >= MAX_ACTIONS:
            raise HTTPException(409, f"a Map takes {MAX_ACTIONS} changes and has them")
        payload = body.model_dump(exclude={"theme_id", "action"}, exclude_none=True)
        action = ThemeAction(
            client_id=person.id, theme_id=body.theme_id, action=body.action, payload=payload
        )
        return repo.add_action(action)

    # works without a token, so that someone the page fails for can still say so
    @app.post("/feedback", status_code=201, responses=OVER_A_LIMIT)
    def add_feedback(body: FeedbackRequest, request: Request, visitor: Visitor) -> Feedback:
        count(small_writes, request, "notes")
        return repo.add_feedback(
            Feedback(client_id=visitor.id if visitor else NOBODY, text=body.text)
        )

    return app


app = create_app()
