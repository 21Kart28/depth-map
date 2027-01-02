import logging
import math
import os
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import psycopg
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.body_limit import RequestBodyLimitMiddleware

from depthmap import __version__, made_up
from depthmap.accounts import Accounts
from depthmap.config import Settings
from depthmap.docs import add_docs_page
from depthmap.errors import MAX_BODY_BYTES, add_error_handling
from depthmap.google import Google, GoogleAccounts
from depthmap.limits import DAY_SECONDS, RateLimiter
from depthmap.models import HealthResponse
from depthmap.pipeline import Pipeline
from depthmap.providers import (
    EmbeddingProvider,
    FakeProvider,
    LLMProvider,
    get_embedding_provider,
    get_provider,
)
from depthmap.questions import load_bank
from depthmap.routes import admin, entries, people, sharing
from depthmap.routes import google as google_routes
from depthmap.routes import map as map_routes
from depthmap.shared import Services
from depthmap.sharing import ENDED_DAYS
from depthmap.store import Repository, get_repository

logger = logging.getLogger(__name__)

DESCRIPTION = (
    "Clients answer one question at a time between sessions, and their therapist reads what they "
    "share on one page. POST /entries checks an answer for danger and then picks its themes from a "
    "fixed list. GET /therapist/clients/{id} is the page, made only from answers the client "
    "shares. POST /demo gives tokens for a made-up therapist and her clients, to try it with."
)

# answers that may wait for the model at once
MODEL_PLACES = 20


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
    google: Google | None = None,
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
    # with earlier answers in the prompt, the question asked back and the relational episode of
    # a shared answer can repeat an answer that is not shared
    if settings.sharing and settings.embedding_provider != "none":
        raise ValueError(
            "DEPTHMAP_SHARING needs DEPTHMAP_EMBEDDING_PROVIDER=none: the model must not see "
            "earlier answers"
        )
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
    # the made-up people share whatever the settings say, so no earlier answers here either
    example_pipeline = replace(pipeline, settings=settings.for_the_example(), embedder=None)
    accounts = Accounts(repo, settings.invite_code)
    if settings.google_client_id and google is None:
        google = Google(
            settings.google_client_id,
            settings.google_client_secret,
            settings.google_id_key,
            settings.page,
        )
    if google:
        accounts = GoogleAccounts(repo, settings.invite_code, google)
    services = Services(
        settings=settings,
        repo=repo,
        bank=bank,
        pipeline=pipeline,
        guest_pipeline=guest_pipeline,
        accounts=accounts,
        # the provider a visitor without an account gets, because the page tells them where
        # their answers go before they have a token
        health=HealthResponse(
            status="ok",
            version=__version__,
            provider=guest_pipeline.provider.name,
            risk_check=guest_pipeline.risk_reader,
            commit=os.environ.get("RENDER_GIT_COMMIT"),
            sharing=settings.sharing,
        ),
        limiter=RateLimiter(settings.rate_limit_client, settings.rate_limit_total),
        # the database counts the total
        day_limiter=RateLimiter(settings.rate_limit_client_day, math.inf, DAY_SECONDS),
        # ten times as many: someone who marks every dot on a Map sends a change for each
        small_writes=RateLimiter(10 * settings.rate_limit_client, 10 * settings.rate_limit_total),
        example_pipeline=example_pipeline,
        demo_limiter=RateLimiter(made_up.DEMO_TRIES, made_up.DEMO_TRIES_TOTAL),
        demo_answers=RateLimiter(made_up.DEMO_ANSWERS, math.inf, DAY_SECONDS),
        demo_lines=RateLimiter(made_up.DEMO_LINES, math.inf, DAY_SECONDS),
        model_places=MODEL_PLACES,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # opening the database brings its tables up to date, and a migration that fails stops
        # the deploy here. A database that cannot be reached does not: the crisis lines need
        # none, and Neon may be waking up
        try:
            repo.ping()
            # a note that nobody looks at any more goes too, as the privacy page says
            repo.forget_ended(datetime.now(UTC) - timedelta(days=ENDED_DAYS))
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
    app.state.services = services
    add_docs_page(app)
    # counts what arrives, for a request that does not say how long it is
    app.add_middleware(RequestBodyLimitMiddleware, max_body_size=MAX_BODY_BYTES)
    add_error_handling(app, pipeline.safe_response)
    # added last, which puts it around the rest: a browser hides a reply without these headers
    # from the page
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    for routes in (admin, people, entries, map_routes, sharing):
        app.include_router(routes.router)
    if google:
        app.include_router(google_routes.router)
    return app


app = create_app()
