"""Every error the API answers with, as {"error", "detail"}, and what is logged about it."""

import logging
import re
import sqlite3
import traceback
from http import HTTPStatus

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from depthmap.accounts import Refused
from depthmap.analysis import AnalysisParseError, AnalysisValidationError, problem_text
from depthmap.ask import NoAnswer
from depthmap.limits import WINDOW_SECONDS
from depthmap.pipeline import BudgetReached, DailyLimitReached, FlaggedNotStored
from depthmap.providers import ProviderError, ProviderRefusal
from depthmap.safety import SafeResponse
from depthmap.store import AnswersDeleted, NameTaken, OldSchemaError, PersonGone, QuestionGone

logger = logging.getLogger(__name__)

# where someone writes what the risk check reads
TAKES_TEXT = {("POST", "/entries"), ("POST", "/ask")}
AGENDA = re.compile("/me/shares/[^/]+/agenda")
# the longest answer allowed takes about 60,000 bytes when every letter is an emoji
MAX_BODY_BYTES = 100_000


def add_error_handling(app: FastAPI, safe_response: SafeResponse) -> None:
    def error_response(
        request: Request, status: int, error: str, detail: str, headers: dict | None = None
    ) -> JSONResponse:
        body = {"error": error, "detail": detail}
        # with every error here, flagged or not: often the check has not read the text, or missed
        # what is in it. The whole fixed reply cannot go out, because it says the entry is saved
        path = request.url.path
        if (request.method, path) in TAKES_TEXT or AGENDA.fullmatch(path):
            lines = {"emergency", "resources_intro", "resources"}
            body |= safe_response.model_dump(include=lines)
        return JSONResponse(body, status, headers)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        # the length limits in the models are checked only once the whole body is in memory
        if int(request.headers.get("content-length", 0)) > MAX_BODY_BYTES:
            return error_response(request, 413, "content_too_large", "the request is too large")
        try:
            response = await call_next(request)
            response.headers["Cache-Control"] = "no-store"
            return response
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
        return error_response(request, 500, "not_stored", "this could not be saved")

    @app.exception_handler(Refused)
    async def refused(request: Request, error: Refused):
        wait = {"Retry-After": str(WINDOW_SECONDS)} if error.status_code == 429 else None
        return error_response(request, error.status_code, error.error, error.detail, wait)

    @app.exception_handler(NameTaken)
    async def name_taken(request: Request, error: NameTaken):
        return await refused(request, Refused("username_taken"))

    @app.exception_handler(AnswersDeleted)
    async def answers_deleted(request: Request, error: AnswersDeleted):
        return error_response(
            request, 409, "answers_deleted", "your answers were deleted meanwhile"
        )

    # they deleted themselves while the model was reading the answer
    @app.exception_handler(PersonGone)
    async def person_gone(request: Request, error: PersonGone):
        return await refused(request, Refused("not_signed_in"))
