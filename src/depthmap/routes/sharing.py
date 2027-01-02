"""What a person shares with a therapist, what the therapist reads, and the made-up example."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BeforeValidator

from depthmap import made_up
from depthmap.accounts import Refused, token_hash
from depthmap.map import ThemeAction
from depthmap.models import Entry, Person, storable
from depthmap.shared import (
    BUSY,
    CONFLICT,
    NOT_ALLOWED,
    NOT_SIGNED_IN,
    OVER_A_LIMIT,
    TOKEN_NEEDED,
    Services,
    Shared,
    SignedIn,
)
from depthmap.sharing import (
    CODE_DAYS,
    CodeRequest,
    Demo,
    MySharing,
    NewShare,
    PatientOut,
    Share,
    ShareOut,
    ShareRequest,
    TherapistMap,
    choices,
    may_share,
    patient_out,
    share_out,
    therapist_map,
    view_out,
)

router = APIRouter()

# for one person, used or not
MAX_SHARES = 10
# the newest rows of the log that GET /me/sharing gives
MAX_VIEWS = 100

ShareId = Annotated[str, BeforeValidator(storable)]


def need_therapist(person: SignedIn, s: Shared) -> Person:
    if person.role != "therapist":
        raise Refused("not_a_therapist")
    # an account made while the setting was on reads nothing once it is off again
    if not (person.made_up_name or s.settings.sharing):
        raise Refused("sharing_off")
    return person


Therapist = Annotated[Person, Depends(need_therapist)]


def may_invite(person: Person, s: Services) -> bool:
    # a guest cannot sign in again, so nobody could tell who the therapist is reading about
    real = s.settings.sharing and person.username
    return person.role == "patient" and bool(person.made_up_name or real)


def answers(person_id: str, s: Services) -> tuple[list[Entry], list[ThemeAction]]:
    return s.repo.list(person_id, limit=None, analyzed=True), s.repo.list_actions(person_id)


def own_share(share_id: str, person: Person, s: Services) -> Share:
    # looked for among the person's own, so no id can reach someone else's
    for share in s.repo.list_shares(person.id):
        if share.id == share_id:
            return share
    raise HTTPException(404, "share not found")


def check_themes(
    themes: list[str], entries: list[Entry], actions: list[ThemeAction], s: Services
) -> None:
    known = {choice.id for choice in choices(entries, actions, s.pipeline.codebook)}
    if not set(themes) <= known:
        raise HTTPException(422, "a theme that is on none of your answers")


def read_map(share: Share, s: Services) -> TherapistMap:
    with s.drawing_map:
        entries, actions = answers(share.patient_id, s)
        return therapist_map(share, entries, actions, s.pipeline.codebook, s.bank)


@router.get("/me/sharing", responses=NOT_SIGNED_IN)
def get_sharing(person: SignedIn, s: Shared) -> MySharing:
    entries, actions = answers(person.id, s)
    return MySharing(
        allowed=may_invite(person, s),
        choices=choices(entries, actions, s.pipeline.codebook),
        shares=[share_out(share, entries, actions) for share in s.repo.list_shares(person.id)],
        views=[view_out(view) for view in s.repo.list_views(person.id, MAX_VIEWS)],
    )


@router.post(
    "/me/shares",
    status_code=201,
    responses=NOT_SIGNED_IN | NOT_ALLOWED | CONFLICT | OVER_A_LIMIT,
)
def add_share(body: ShareRequest, request: Request, person: SignedIn, s: Shared) -> NewShare:
    if not may_invite(person, s):
        raise Refused("sharing_off")
    s.count(s.small_writes, request, "changes")
    entries, actions = answers(person.id, s)
    check_themes(body.themes, entries, actions, s)
    if len(s.repo.list_shares(person.id)) >= MAX_SHARES:
        raise HTTPException(409, f"a person takes {MAX_SHARES} shares and has them")
    code = secrets.token_urlsafe(9)
    now = datetime.now(UTC)
    share = Share(
        id=secrets.token_hex(16),
        patient_id=person.id,
        code_hash=token_hash(code),
        themes=body.themes,
        created_at=now,
        changed_at=now,
    )
    s.repo.add_share(share)
    return NewShare(**share_out(share, entries, actions).model_dump(), code=code)


@router.put("/me/shares/{share_id}", responses=TOKEN_NEEDED)
def change_share(share_id: ShareId, body: ShareRequest, person: SignedIn, s: Shared) -> ShareOut:
    share = own_share(share_id, person, s)
    entries, actions = answers(person.id, s)
    check_themes(body.themes, entries, actions, s)
    now = datetime.now(UTC)
    s.repo.set_share_themes(share.id, body.themes, now)
    changed = share.model_copy(update={"themes": body.themes, "changed_at": now})
    return share_out(changed, entries, actions)


@router.delete("/me/shares/{share_id}", status_code=204, responses=TOKEN_NEEDED)
def delete_share(share_id: ShareId, person: SignedIn, s: Shared) -> None:
    """Take a share back, whether its code was used or not."""
    s.repo.delete_share(own_share(share_id, person, s).id)


# not in the log: it is the person looking at their own answers
@router.get("/me/shares/{share_id}/preview", responses=TOKEN_NEEDED)
def preview_share(share_id: ShareId, person: SignedIn, s: Shared) -> TherapistMap:
    """What the therapist of this share gets."""
    return read_map(own_share(share_id, person, s), s)


# not in the log: it shows no answers
@router.get("/therapist/patients", responses=NOT_SIGNED_IN | NOT_ALLOWED)
def list_patients(person: Therapist, s: Shared) -> list[PatientOut]:
    return [patient_out(share) for share in s.repo.list_patients(person.id)]


@router.post(
    "/therapist/patients",
    status_code=201,
    responses=TOKEN_NEEDED | NOT_ALLOWED | OVER_A_LIMIT,
)
def add_patient(body: CodeRequest, request: Request, person: Therapist, s: Shared) -> PatientOut:
    """Use a person's code. It works once."""
    s.accounts.count_try(s.address(request))
    now = datetime.now(UTC)
    share = s.repo.find_share_by_code(token_hash(body.code))
    usable = (
        share
        and now - share.created_at < timedelta(days=CODE_DAYS)
        and may_share(share.patient_made_up, bool(person.made_up_name), s.settings.sharing)
    )
    # one reply for every reason, so a guess learns nothing about a code
    if not (usable and s.repo.accept_share(share.id, person.id, now)):
        raise Refused("wrong_share_code")
    return patient_out(share.model_copy(update={"accepted_at": now, "changed_at": now}))


@router.get(
    "/therapist/patients/{share_id}/map",
    responses=TOKEN_NEEDED | NOT_ALLOWED | OVER_A_LIMIT,
)
def get_patient_map(
    share_id: ShareId, request: Request, person: Therapist, s: Shared
) -> TherapistMap:
    s.count(s.small_writes, request, "reads")
    # written to the person's log before any of their answers is read
    share = s.repo.view_share(share_id, person.id, datetime.now(UTC))
    # the same reply for a share that never was, was taken back or is someone else's
    if share is None:
        raise HTTPException(404, "patient not found")
    found = read_map(share, s)
    # the read can wait its turn for seconds, and the person may have taken the share back or
    # changed it meanwhile. What was read then is more than they share now
    held = {each.id: each.changed_at for each in s.repo.list_patients(person.id)}
    if held.get(share.id) != share.changed_at:
        raise HTTPException(404, "patient not found")
    return found


@router.delete(
    "/therapist/patients/{share_id}",
    status_code=204,
    responses=TOKEN_NEEDED | NOT_ALLOWED,
)
def drop_patient(share_id: ShareId, person: Therapist, s: Shared) -> None:
    if share_id not in {share.id for share in s.repo.list_patients(person.id)}:
        raise HTTPException(404, "patient not found")
    s.repo.delete_share(share_id)


@router.post("/demo", status_code=201, responses=OVER_A_LIMIT | BUSY)
def make_demo(request: Request, s: Shared) -> Demo:
    """A made-up therapist and made-up patients of this visitor's own, for a day."""
    s.count(s.demo_limiter, request, "examples")
    now = datetime.now(UTC)
    if s.repo.delete_made_up(now - timedelta(hours=made_up.DEMO_HOURS)) >= made_up.MAX_DEMOS:
        raise Refused("service_unavailable")
    made = made_up.build(now)
    s.repo.add_made_up(made.people, made.sessions, made.entries, made.actions, made.shares)
    return made.demo
