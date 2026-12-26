"""The Map, what a person changes on it, and notes about the app."""

from fastapi import APIRouter, HTTPException, Request

from depthmap.map import MapResponse, ThemeAction, ThemeActionRequest, compute
from depthmap.models import NOBODY, Feedback, FeedbackRequest
from depthmap.shared import CONFLICT, NOT_SIGNED_IN, OVER_A_LIMIT, Shared, SignedIn, Visitor

router = APIRouter()

# for one person. GET /map replays all of them, and 200,000 held everyone's Map up for seconds
MAX_ACTIONS = 1000


@router.get("/map", responses=NOT_SIGNED_IN)
def get_map(person: SignedIn, s: Shared) -> MapResponse:
    with s.drawing_map:
        entries = s.repo.list(person.id, limit=None, analyzed=True)
        actions = s.repo.list_actions(person.id)
        return compute(entries, actions, s.pipeline.codebook, s.bank)


@router.post("/map/actions", status_code=201, responses=NOT_SIGNED_IN | CONFLICT | OVER_A_LIMIT)
def add_theme_action(
    body: ThemeActionRequest, request: Request, person: SignedIn, s: Shared
) -> ThemeAction:
    s.count(s.small_writes, request, "changes")
    if len(s.repo.list_actions(person.id)) >= MAX_ACTIONS:
        raise HTTPException(409, f"a Map takes {MAX_ACTIONS} changes and has them")
    payload = body.model_dump(exclude={"theme_id", "action"}, exclude_none=True)
    action = ThemeAction(
        client_id=person.id, theme_id=body.theme_id, action=body.action, payload=payload
    )
    return s.repo.add_action(action)


# works without a token, so that someone the page fails for can still say so
@router.post("/feedback", status_code=201, responses=OVER_A_LIMIT)
def add_feedback(body: FeedbackRequest, request: Request, visitor: Visitor, s: Shared) -> Feedback:
    s.count(s.small_writes, request, "notes")
    return s.repo.add_feedback(
        Feedback(client_id=visitor.id if visitor else NOBODY, text=body.text)
    )
