import logging
import secrets
import sqlite3
import traceback
from contextlib import contextmanager
from http import HTTPStatus
from threading import BoundedSemaphore
from typing import Annotated

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from depthmap import __version__
from depthmap.analysis import AnalysisParseError, AnalysisValidationError, problem_text
from depthmap.ask import NoAnswer
from depthmap.config import Settings
from depthmap.docs import add_docs_page
from depthmap.limits import WINDOW_SECONDS, RateLimiter, client_key
from depthmap.map import MapResponse, ThemeAction, ThemeActionRequest, compute
from depthmap.models import (
    DEFAULT_CLIENT_ID,
    AdminStats,
    AskReply,
    AskRequest,
    ClientId,
    CreateEntryRequest,
    Entry,
    ErrorResponse,
    Feedback,
    FeedbackRequest,
    HealthResponse,
    Question,
    QuestionV2,
    Usage,
)
from depthmap.pipeline import DailyLimitReached, Pipeline
from depthmap.providers import (
    EmbeddingProvider,
    LLMProvider,
    ProviderError,
    ProviderRefusal,
    get_embedding_provider,
    get_provider,
)
from depthmap.questions import load_bank
from depthmap.safety import SafeResponse
from depthmap.store import OldSchemaError, Repository, get_repository
from depthmap.trace import summarize

logger = logging.getLogger(__name__)

DESCRIPTION = (
    "Depth Map asks one reflective question at a time and stores each answer with an analysis "
    "of it: themes picked from a fixed codebook, tone, a short reflection and a follow-up "
    "question. GET /map lists the themes that keep coming back. Entries are kept in a SQLite "
    "file, or in PostgreSQL when DEPTHMAP_DATABASE_URL is set."
)

NOT_FOUND = {404: {"model": ErrorResponse}}
ANALYSIS_FAILED = {502: {"model": ErrorResponse}}
OVER_A_LIMIT = {429: {"model": ErrorResponse}}
BUSY = {503: {"model": ErrorResponse}}
TOKEN_NEEDED = {401: {"model": ErrorResponse}} | NOT_FOUND


# the longest answer allowed takes about 60,000 bytes when every letter is an emoji
MAX_BODY_BYTES = 100_000
# answers that may wait for the model at once
MODEL_PLACES = 20


def error_response(
    status_code: int, error: str, detail: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"error": error, "detail": detail}, status_code, headers)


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
    pipeline = Pipeline(settings, provider, embedder, repo)
    limiter = RateLimiter(settings.rate_limit_client, settings.rate_limit_total)
    model_places = BoundedSemaphore(MODEL_PLACES)
    healthy = HealthResponse(status="ok", version=__version__, provider=provider.name)

    app = FastAPI(
        title="Depth Map API", version=__version__, description=DESCRIPTION, docs_url=None
    )
    add_docs_page(app)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # the length limits in the models are checked only once the whole body is in memory
        if int(request.headers.get("content-length", 0)) > MAX_BODY_BYTES:
            return error_response(413, "content_too_large", "the request is too large")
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
            return error_response(500, "internal_error", "internal error")

    # added last, which puts it around the rest: a browser hides a reply without these headers
    # from the page
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @contextmanager
    def place(request: Request, text: str):
        """Let one text through to the model, or turn it away when a limit is reached."""
        host = request.client.host
        if settings.client_ip_header:
            host = request.headers.get(settings.client_ip_header, host)
        # someone the phrase lists flag gets the crisis lines however many answers came before
        flagged = pipeline.phrase_lists_flag(text)
        # half the threads stay free of model calls, so the crisis lines never wait for one
        if not flagged and not model_places.acquire(blocking=False):
            raise HTTPException(503, "too busy, try again in a minute", {"Retry-After": "60"})
        try:
            # after the 503, so being told to come back does not use up a try
            if not limiter.allow(client_key(host)) and not flagged:
                raise HTTPException(
                    429,
                    "too many answers, try again in 10 minutes",
                    {"Retry-After": str(WINDOW_SECONDS)},
                )
            yield
        finally:
            if not flagged:
                model_places.release()

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException):
        name = HTTPStatus(error.status_code).phrase.lower().replace(" ", "_")
        return error_response(error.status_code, name, error.detail, error.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        problems = [problem_text(problem) for problem in error.errors()]
        return error_response(422, "validation_error", "; ".join(problems))

    @app.exception_handler(ProviderError)
    async def provider_error(request: Request, error: ProviderError):
        logger.error("%s", error)
        return error_response(502, "provider_error", str(error))

    # the handler for the closest class wins, so a refusal lands here and not in provider_error
    @app.exception_handler(ProviderRefusal)
    async def provider_refusal(request: Request, error: ProviderRefusal):
        logger.error("%s", error)
        return error_response(502, "provider_refusal", str(error))

    @app.exception_handler(AnalysisParseError)
    async def analysis_parse_error(request: Request, error: AnalysisParseError):
        logger.error("analysis failed validation twice: %s", error)
        return error_response(502, "analysis_parse_error", str(error))

    @app.exception_handler(AnalysisValidationError)
    async def analysis_validation_error(request: Request, error: AnalysisValidationError):
        logger.error("analysis was rejected twice: %s", error)
        return error_response(502, "analysis_validation_error", str(error))

    @app.exception_handler(NoAnswer)
    async def no_answer(request: Request, error: NoAnswer):
        logger.error("%s", error)
        return error_response(502, "no_answer", str(error))

    @app.exception_handler(DailyLimitReached)
    async def daily_limit_reached(request: Request, error: DailyLimitReached):
        logger.warning("%s", error)
        return error_response(429, "daily_limit_reached", str(error))

    @app.exception_handler(OldSchemaError)
    async def old_schema(request: Request, error: OldSchemaError):
        logger.error("%s", error)
        return error_response(500, "old_schema", str(error))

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

    @app.get("/questions")
    def list_questions() -> list[Question] | list[QuestionV2]:
        return bank.questions

    # declared before /questions/{question_id}, or "next" would be read as an id
    @app.get("/questions/next")
    def next_question(client_id: ClientId = DEFAULT_CLIENT_ID) -> Question | QuestionV2:
        return bank.next(repo.question_history(client_id))

    @app.get("/questions/{question_id}", responses=NOT_FOUND)
    def get_question(question_id: str) -> Question | QuestionV2:
        question = bank.get(question_id)
        if question is None:
            raise HTTPException(404, "question not found")
        return question

    @app.post(
        "/entries",
        status_code=201,
        responses=NOT_FOUND | ANALYSIS_FAILED | OVER_A_LIMIT | BUSY,
    )
    def create_entry(body: CreateEntryRequest, request: Request) -> Entry | SafeResponse:
        question = bank.get(body.question_id)
        if question is None:
            raise HTTPException(404, "question not found")
        with place(request, body.response):
            reply = pipeline.submit(question, body.response, body.client_id, body.client_emotion)
        if isinstance(reply, Entry):
            logger.info("stored entry %s for question %s", reply.id, question.id)
        else:
            logger.info("an answer to question %s was flagged", question.id)
        return reply

    @app.post("/ask", responses=ANALYSIS_FAILED | OVER_A_LIMIT | BUSY)
    def ask_about_entries(body: AskRequest, request: Request) -> AskReply | SafeResponse:
        with place(request, body.question):
            return pipeline.ask(body.question, body.client_id)

    @app.get("/entries")
    def list_entries(
        client_id: ClientId = DEFAULT_CLIENT_ID, limit: Annotated[int, Query(ge=1, le=100)] = 20
    ) -> list[Entry]:
        return repo.list(client_id, limit)

    @app.get("/entries/{entry_id}", responses=NOT_FOUND)
    def get_entry(entry_id: str) -> Entry:
        entry = repo.get(entry_id)
        if entry is None:
            raise HTTPException(404, "entry not found")
        return entry

    @app.get("/map")
    def get_map(client_id: ClientId = DEFAULT_CLIENT_ID) -> MapResponse:
        entries = repo.list(client_id, limit=None)
        return compute(entries, repo.list_actions(client_id), pipeline.codebook, bank)

    @app.post("/map/actions", status_code=201)
    def add_theme_action(body: ThemeActionRequest) -> ThemeAction:
        payload = body.model_dump(exclude={"client_id", "theme_id", "action"}, exclude_none=True)
        action = ThemeAction(
            client_id=body.client_id, theme_id=body.theme_id, action=body.action, payload=payload
        )
        return repo.add_action(action)

    @app.post("/feedback", status_code=201)
    def add_feedback(body: FeedbackRequest) -> Feedback:
        return repo.add_feedback(Feedback(client_id=body.client_id, text=body.text))

    return app


app = create_app()
