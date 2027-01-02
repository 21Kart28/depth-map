"""What a therapist may read of a person's Map. No route is defined here.

A share is a set of themes. An answer is shared only when every theme on it is in that set, and
only shared answers, with the changes a person made to shared themes, go into compute(). So no
count, passage, link or date on the therapist's Map can come from anything else.
"""

from collections import Counter
from datetime import datetime, timedelta
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, field_validator

from depthmap.codebook import Codebook
from depthmap.map import Actions, MapResponse, ThemeAction, compute
from depthmap.models import Entry, Theme
from depthmap.questions import QuestionBank

# how long a code can be used after it was made
CODE_DAYS = 7


class Share(BaseModel):
    """The themes one person lets one therapist read. The therapist is the one who used the code."""

    id: str
    patient_id: str
    # None until the code is used
    therapist_id: str | None = None
    # the sha256 of the code, and None once it was used
    code_hash: str | None = None
    themes: list[str]
    created_at: datetime
    accepted_at: datetime | None = None
    # the last time the themes changed, or the code was used
    changed_at: datetime
    # the three below are not stored with the share: the store reads them from the people table
    patient_name: str | None = None
    therapist_name: str | None = None
    patient_made_up: bool = False


class View(BaseModel):
    """One time a therapist opened a person's Map."""

    patient_id: str
    therapist_id: str
    # kept as text, so the log still names the therapist after their account is gone
    therapist_name: str
    # what the share held at that moment
    themes: list[str]
    created_at: datetime


class ThemeChoice(BaseModel):
    """A theme a person could share, and how many of their answers have it."""

    id: str
    label: str
    answers: int


class ShareOut(BaseModel):
    """One share as its owner sees it."""

    id: str
    therapist: str | None
    themes: list[str]
    # how many answers it shows right now
    answers: int
    created_at: datetime
    accepted_at: datetime | None
    # when the code stops working, and None once it was used
    expires_at: datetime | None


class NewShare(ShareOut):
    """A share with its code. The code is in no other reply and cannot be asked for again."""

    code: str


class ViewOut(BaseModel):
    therapist: str
    viewed_at: datetime
    themes: list[str]


class MySharing(BaseModel):
    """Body of GET /me/sharing."""

    allowed: bool
    choices: list[ThemeChoice]
    shares: list[ShareOut]
    views: list[ViewOut]


class ShareRequest(BaseModel):
    """Body of POST /me/shares and PUT /me/shares/{id}."""

    themes: list[Theme] = Field(min_length=1, max_length=60)

    @field_validator("themes")
    @classmethod
    def no_repeated_theme(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("the same theme twice")
        return value


class CodeRequest(BaseModel):
    """Body of POST /therapist/patients."""

    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class PatientOut(BaseModel):
    """One person who shares with a therapist. The share's id stands for the person."""

    share_id: str
    name: str
    made_up: bool
    themes: int
    shared_since: datetime
    changed_at: datetime


class SharedTheme(BaseModel):
    id: str
    label: str


class TherapistMap(BaseModel):
    """A person's Map as their therapist gets it."""

    name: str
    made_up: bool
    themes: list[SharedTheme]
    map: MapResponse
    changed_at: datetime


class DemoPerson(BaseModel):
    name: str
    token: str


class Demo(BaseModel):
    """Body of POST /demo: the tokens of one set of made-up people."""

    therapist: DemoPerson
    patients: list[DemoPerson]


def may_share(patient_made_up: bool, therapist_made_up: bool, sharing: bool) -> bool:
    """Made-up people share with each other, and real accounts only when the setting is on."""
    if patient_made_up or therapist_made_up:
        return patient_made_up and therapist_made_up
    return sharing


def themes_on(entries: list[Entry], actions: list[ThemeAction]) -> dict[str, set[str]]:
    """The themes on each analyzed answer: its analysis's and the ones added to it by hand."""
    found = {entry.id: set(entry.analysis.themes) for entry in entries if entry.analysis}
    for action in actions:
        # a theme that was retired later stays on its answers here: the answer is still about it
        if action.action == "add":
            for entry_id in action.payload.get("entry_ids", []):
                if entry_id in found:
                    found[entry_id].add(action.theme_id)
    return found


def shared_entries(
    entries: list[Entry], actions: list[ThemeAction], themes: set[str]
) -> list[Entry]:
    """The answers a share with these themes shows."""
    on = themes_on(entries, actions)
    by_id = {entry.id: entry for entry in entries}

    def shared(entry: Entry | None) -> bool:
        # up the chain: a follow-up question was written from the answer before it and can quote it
        while entry:
            mine = on.get(entry.id)
            if not mine or not mine <= themes:
                return False
            if entry.follow_up_to is None:
                return True
            entry = by_id.get(entry.follow_up_to)
        return False

    return [entry for entry in entries if shared(entry)]


def shared_actions(
    actions: list[ThemeAction], themes: set[str], entry_ids: set[str]
) -> list[ThemeAction]:
    """The changes to shared themes, with only shared answers in them."""
    kept = []
    for action in actions:
        if action.theme_id not in themes:
            continue
        if action.action in ("rename", "retire"):
            kept.append(action)
        elif action.action in ("add", "mark"):
            listed = action.payload.get("entry_ids", [])
            ids = [i for i in listed if i in entry_ids]
            # an add that never had answers puts a retired theme back. One whose answers are all
            # unshared is left out, or the Map would show that the theme was added somewhere
            if ids or (action.action == "add" and not listed):
                payload = action.payload | {"entry_ids": ids}
                kept.append(action.model_copy(update={"payload": payload}))
        elif action.action in ("link", "unlink") and action.payload.get("into") in themes:
            kept.append(action)
    return kept


def shared_map(
    entries: list[Entry],
    actions: list[ThemeAction],
    themes: set[str],
    codebook: Codebook,
    bank: QuestionBank | None,
    now: datetime | None = None,
) -> MapResponse:
    """compute() on what a share shows."""
    shown = shared_entries(entries, actions, themes)
    kept = shared_actions(actions, themes, {entry.id for entry in shown})
    result = compute(shown, kept, codebook, bank, now=now)
    # a candidate is the model's phrase for something no theme covers, so nobody chose to share it
    return result.model_copy(update={"candidates": []})


def label_of(theme: str, labels: dict[str, str], codebook: Codebook) -> str:
    code = codebook.get(theme)
    return labels.get(theme) or (code.label if code else theme)


def choices(
    entries: list[Entry], actions: list[ThemeAction], codebook: Codebook
) -> list[ThemeChoice]:
    """Every theme on a person's answers, the one on most answers first."""
    labels = Actions(actions).labels
    counts = Counter(theme for themes in themes_on(entries, actions).values() for theme in themes)
    found = [
        ThemeChoice(id=theme, label=label_of(theme, labels, codebook), answers=answers)
        for theme, answers in counts.items()
    ]
    return sorted(found, key=lambda choice: (-choice.answers, choice.id))


def share_out(share: Share, entries: list[Entry], actions: list[ThemeAction]) -> ShareOut:
    unused = share.therapist_id is None
    return ShareOut(
        id=share.id,
        therapist=share.therapist_name,
        themes=share.themes,
        answers=len(shared_entries(entries, actions, set(share.themes))),
        created_at=share.created_at,
        accepted_at=share.accepted_at,
        expires_at=share.created_at + timedelta(days=CODE_DAYS) if unused else None,
    )


def view_out(view: View) -> ViewOut:
    return ViewOut(therapist=view.therapist_name, viewed_at=view.created_at, themes=view.themes)


def patient_out(share: Share) -> PatientOut:
    return PatientOut(
        share_id=share.id,
        name=share.patient_name,
        made_up=share.patient_made_up,
        themes=len(share.themes),
        shared_since=share.accepted_at,
        changed_at=share.changed_at,
    )


def therapist_map(
    share: Share,
    entries: list[Entry],
    actions: list[ThemeAction],
    codebook: Codebook,
    bank: QuestionBank | None,
) -> TherapistMap:
    """What the therapist of a share gets, from all of the person's answers and changes."""
    themes = set(share.themes)
    shown = {entry.id for entry in shared_entries(entries, actions, themes)}
    # the names the Map below has too, so only those of shared themes
    labels = Actions(shared_actions(actions, themes, shown)).labels
    return TherapistMap(
        name=share.patient_name,
        made_up=share.patient_made_up,
        themes=[
            SharedTheme(id=theme, label=label_of(theme, labels, codebook)) for theme in share.themes
        ],
        map=shared_map(entries, actions, themes, codebook, bank),
        changed_at=share.changed_at,
    )
