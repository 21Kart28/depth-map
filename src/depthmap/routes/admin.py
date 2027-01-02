"""Health checks and the numbers about use."""

import secrets
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException

from depthmap.models import AdminStats, HealthResponse
from depthmap.shared import TOKEN_NEEDED, Shared
from depthmap.trace import summarize

router = APIRouter()

# the routes are plain def, not async def, so FastAPI runs them in one of 40 worker threads
# and a blocking model call does not hold up the others. /health waits for nothing, so it
# is async and answers even when every thread is taken


# Render calls this every few seconds, so it leaves the database alone: a query each time
# would keep Neon awake and use up its free hours
@router.get("/health")
async def health(s: Shared) -> HealthResponse:
    return s.health


# a wrong URL or a database that is down fails here and not on the first real request
@router.get("/health/db")
def database_health(s: Shared) -> HealthResponse:
    s.repo.ping()
    return s.health


# only with the token: on a site with few clients a therapist could watch the count of answers go up
# after each one a client keeps
@router.get("/admin/stats", responses=TOKEN_NEEDED)
def admin_stats(s: Shared, authorization: Annotated[str, Header()] = "") -> AdminStats:
    if not s.settings.admin_token:
        raise HTTPException(404, "no admin token is set")
    expected = f"Bearer {s.settings.admin_token.get_secret_value()}"
    # compared as bytes: compare_digest refuses a str with letters outside ASCII
    if not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401, "wrong admin token")
    usage, days = s.repo.usage(), s.repo.usage_by_day()
    return AdminStats(
        sessions=usage.sessions,
        answers=usage.answers,
        feedback=sum(day.feedback for day in days),
        days=days,
        model_calls=summarize(s.repo.list_model_calls(limit=2000)),
    )
