"""Map: which codebook themes come back across one client's entries, with the entries behind them.

Everything here is a count or a date with its sources attached. There is no trend, score or
prediction, and nothing says one theme causes another.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from depthmap.codebook import Codebook
from depthmap.models import DEFAULT_CLIENT_ID, ClientId, Entry, Theme
from depthmap.questions import QuestionBank

PASSAGE_LENGTH = 240


class ThemeAction(BaseModel):
    """One thing a clinician did to a theme. Kept as a log; compute() replays it in order."""

    client_id: str
    theme_id: str
    action: Literal["acknowledge", "merge", "rename", "retire", "add"]
    # merge: {"into": theme id}. rename: {"label": text}.
    # add: {"label": text, "entry_ids": [ids]}, a theme the clinician saw and the model did not
    payload: dict = {}
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ThemeActionRequest(BaseModel):
    """Body of POST /map/actions. into is for merge, label for rename and add."""

    client_id: ClientId = DEFAULT_CLIENT_ID
    theme_id: Theme
    action: Literal["acknowledge", "merge", "rename", "retire", "add"]
    into: str | None = None
    label: str | None = None
    entry_ids: list[str] = []

    # the log is replayed on every GET /map, so an action missing its field would break the
    # Map for good if it were stored
    @model_validator(mode="after")
    def has_what_the_action_needs(self):
        if self.action == "merge" and not self.into:
            raise ValueError("merge needs into")
        if self.action == "rename" and not self.label:
            raise ValueError("rename needs label")
        return self


class Passage(BaseModel):
    entry_id: str
    created_at: datetime
    text: str


class CoOccurring(BaseModel):
    id: str
    label: str
    count: int


class MapTheme(BaseModel):
    id: str
    label: str
    source: Literal["codebook", "clinician"]
    count: int
    # entries where the question asked for this theme by design, and entries where it did not
    prompted_count: int
    unprompted_count: int
    first_seen: datetime
    last_seen: datetime
    entry_ids: list[str]
    passages: list[Passage]
    co_occurring: list[CoOccurring]
    contradicting_entry_ids: list[str]
    # set when the theme was acknowledged and has come up again since
    entries_since_acknowledged: int | None = None


class MapCandidate(BaseModel):
    """A phrase the model proposed for something no code covers, waiting for a clinician."""

    text: str
    count: int
    first_seen: datetime
    last_seen: datetime
    entry_ids: list[str]


class MapResponse(BaseModel):
    themes: list[MapTheme]
    candidates: list[MapCandidate]
    generated_at: datetime


class Actions:
    """The state a list of actions leaves behind."""

    def __init__(self, actions: list[ThemeAction]):
        self.merged: dict[str, str] = {}
        self.labels: dict[str, str] = {}
        self.retired: set[str] = set()
        self._acknowledged: dict[str, datetime] = {}
        self.added: dict[str, set[str]] = {}
        for action in sorted(actions, key=lambda a: a.created_at):
            theme, payload = action.theme_id, action.payload
            if action.action == "merge":
                self.merged[theme] = payload["into"]
            elif action.action == "rename":
                self.labels[theme] = payload["label"]
            elif action.action == "retire":
                self.retired.add(theme)
            elif action.action == "acknowledge":
                self._acknowledged[theme] = action.created_at
            elif action.action == "add":
                self.added.setdefault(theme, set()).update(payload.get("entry_ids", []))
                if payload.get("label"):
                    self.labels.setdefault(theme, payload["label"])
                # adding a theme again brings back one that was retired
                self.retired.discard(theme)

    def resolve(self, theme_id: str) -> str:
        """Follow merges to the theme an id now counts as."""
        seen = {theme_id}
        while theme_id in self.merged:
            theme_id = self.merged[theme_id]
            # two themes merged into each other would loop forever
            if theme_id in seen:
                break
            seen.add(theme_id)
        return theme_id

    def acknowledged_at(self, theme_id: str) -> datetime | None:
        """When the theme, or anything since merged into it, was last acknowledged."""
        times = [at for theme, at in self._acknowledged.items() if self.resolve(theme) == theme_id]
        return max(times, default=None)


def excerpt(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= PASSAGE_LENGTH:
        return text
    return text[:PASSAGE_LENGTH].rsplit(" ", 1)[0] + "..."


def compute(
    entries: list[Entry],
    actions: list[ThemeAction],
    codebook: Codebook,
    bank: QuestionBank | None = None,
    min_entries: int = 3,
    min_span_days: int = 14,
    now: datetime | None = None,
) -> MapResponse:
    """Build one client's Map from their entries and the clinician's actions.

    A theme is recurring when it is in at least min_entries entries whose first and last are at
    least min_span_days apart. A theme the clinician added is always shown.
    """
    state = Actions(actions)
    # an entry the risk check flagged has no analysis and takes no part in the Map
    analyzed = [entry for entry in entries if entry.analysis is not None]
    analyzed.sort(key=lambda entry: entry.created_at)

    themes_of: dict[str, set[str]] = {}
    for entry in analyzed:
        themes_of[entry.id] = {state.resolve(theme) for theme in entry.analysis.themes}
    for theme, entry_ids in state.added.items():
        for entry_id in entry_ids & themes_of.keys():
            themes_of[entry_id].add(state.resolve(theme))

    occurrences: dict[str, list[Entry]] = {}
    for entry in analyzed:
        for theme in themes_of[entry.id]:
            occurrences.setdefault(theme, []).append(entry)

    def label(theme: str) -> str:
        code = codebook.get(theme)
        return state.labels.get(theme) or (code.label if code else theme)

    def prompted(entry: Entry, theme: str) -> bool:
        question = bank.get(entry.question_id) if bank else None
        targets = getattr(question, "targets", [])
        return theme in {state.resolve(target) for target in targets}

    added = {state.resolve(theme) for theme in state.added}
    shown = []
    for theme, found in occurrences.items():
        if theme in state.retired:
            continue
        first, last = found[0].created_at, found[-1].created_at
        by_clinician = theme in added
        recurring = len(found) >= min_entries and last - first >= timedelta(days=min_span_days)
        if not (recurring or by_clinician):
            continue
        since = None
        acknowledged = state.acknowledged_at(theme)
        if acknowledged is not None:
            since = sum(entry.created_at > acknowledged for entry in found)
            # acknowledged and nothing new: the clinician has already seen all of this
            if since == 0:
                continue

        together = Counter(
            other
            for entry in found
            for other in themes_of[entry.id]
            if other != theme and other not in state.retired
        )
        code = codebook.get(theme)
        against = {state.resolve(other) for other in (code.contradicted_by if code else [])}
        asked_for = sum(prompted(entry, theme) for entry in found)
        shown.append(
            MapTheme(
                id=theme,
                label=label(theme),
                source="clinician" if code is None and by_clinician else "codebook",
                count=len(found),
                prompted_count=asked_for,
                unprompted_count=len(found) - asked_for,
                first_seen=first,
                last_seen=last,
                entry_ids=[entry.id for entry in found],
                passages=[
                    Passage(entry_id=e.id, created_at=e.created_at, text=excerpt(e.response))
                    for e in found
                ],
                # a pair seen once says nothing, so it takes two entries to be listed
                co_occurring=[
                    CoOccurring(id=other, label=label(other), count=count)
                    for other, count in sorted(
                        together.items(), key=lambda pair: (-pair[1], pair[0])
                    )
                    if count >= 2
                ],
                contradicting_entry_ids=[
                    entry.id
                    for entry in analyzed
                    if entry.created_at >= first and themes_of[entry.id] & against
                ],
                entries_since_acknowledged=since,
            )
        )
    shown.sort(key=lambda theme: (-theme.count, -theme.last_seen.timestamp(), theme.id))

    proposed: dict[str, list[Entry]] = {}
    for entry in analyzed:
        for text in {" ".join(c.lower().split()) for c in entry.analysis.candidate_themes}:
            proposed.setdefault(text, []).append(entry)
    candidates = [
        MapCandidate(
            text=text,
            count=len(found),
            first_seen=found[0].created_at,
            last_seen=found[-1].created_at,
            entry_ids=[entry.id for entry in found],
        )
        for text, found in proposed.items()
    ]
    candidates.sort(key=lambda candidate: (-candidate.count, candidate.text))

    return MapResponse(themes=shown, candidates=candidates, generated_at=now or datetime.now(UTC))
