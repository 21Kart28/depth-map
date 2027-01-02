"""Map: which codebook themes come back across one client's entries, with the entries behind them.

Everything here is a count or a date with its sources attached. There is no trend, score or
prediction, and nothing says one theme causes another. The two things that are a judgment,
whether something helped and what leads to what, only ever come from a person.
"""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, model_validator

from depthmap.codebook import Codebook
from depthmap.models import Branch, Entry, RelationalEpisode, Theme, storable
from depthmap.questions import QuestionBank

PASSAGE_LENGTH = 240
# two themes that have nothing to do with each other often share two answers by chance alone
MIN_TOGETHER = 3

ActionName = Literal["rename", "retire", "add", "mark", "link", "unlink"]
Effect = Literal["helped", "hindered", "both", "neither"]
Typed = Annotated[Theme, BeforeValidator(storable)]
EntryId = Annotated[str, StringConstraints(max_length=64), BeforeValidator(storable)]


class ThemeAction(BaseModel):
    """One thing a person did to a theme. Kept as a log; compute() replays it in order."""

    client_id: str
    theme_id: str
    # any text: a row stored by an older version can have a kind that is gone, and compute()
    # passes over it
    action: str
    # rename: {"label": text}.
    # add: {"label": text, "entry_ids": [ids]}, a theme the clinician saw and the model did not
    # mark: {"entry_ids": [ids], "effect": effect}, what the theme did for them that time
    # link: {"into": theme id, "label": their words}. unlink: {"into": theme id}
    payload: dict = {}
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ThemeActionRequest(BaseModel):
    """Body of POST /map/actions. ThemeAction says which fields go with which action."""

    theme_id: Typed
    action: ActionName
    into: Typed | None = None
    label: Typed | None = None
    # the page marks one answer at a time
    entry_ids: list[EntryId] = Field(default=[], max_length=100)
    effect: Effect | None = None

    # the log is replayed on every GET /map, so an action missing its field would break the
    # Map for good if it were stored
    @model_validator(mode="after")
    def has_what_the_action_needs(self):
        if self.action in ("link", "unlink") and not self.into:
            raise ValueError(f"{self.action} needs into")
        if self.action in ("rename", "link") and not self.label:
            raise ValueError(f"{self.action} needs label")
        if self.action == "mark" and not (self.entry_ids and self.effect):
            raise ValueError("mark needs entry_ids and effect")
        if self.action == "link" and self.into == self.theme_id:
            raise ValueError("a theme cannot be linked to itself")
        return self


class Passage(BaseModel):
    entry_id: str
    created_at: datetime
    text: str


class CoOccurring(BaseModel):
    id: str
    label: str
    count: int
    entry_ids: list[str]


class MapTheme(BaseModel):
    id: str
    label: str
    source: Literal["codebook", "clinician"]
    # the part of the Map it is drawn on; none for a theme the codebook does not have
    branch: str | None = None
    count: int
    # entries where the question may have brought the theme up, and entries where it did not
    prompted_count: int
    unprompted_count: int
    first_seen: datetime
    last_seen: datetime
    entry_ids: list[str]
    passages: list[Passage]
    co_occurring: list[CoOccurring]
    contradicting_entry_ids: list[str]
    # entry id to what a person said the theme did for them that time
    marks: dict[str, Effect] = {}
    # the date of the answer that made it recurring, so the Map can be drawn as of an earlier day
    recurring_since: datetime | None = None
    # always None since a theme can no longer be acknowledged. The page's example still has it
    entries_since_acknowledged: None = None


class MapCandidate(BaseModel):
    """A phrase the model proposed for something no code covers, waiting for a clinician."""

    text: str
    count: int
    first_seen: datetime
    last_seen: datetime
    entry_ids: list[str]


class Moment(BaseModel):
    """One answer as the Map draws it."""

    entry_id: str
    created_at: datetime
    question_text: str
    text: str
    # the client's own word for the feeling, never the model's
    client_emotion: str | None
    relational_episode: RelationalEpisode | None
    change_talk: str | None
    sustain_talk: str | None


class MapLink(BaseModel):
    """A connection a person drew, in their own words. The software never adds one."""

    source: str
    target: str
    label: str
    drawn_at: datetime


class MapResponse(BaseModel):
    # recurring themes, and the ones a clinician added
    themes: list[MapTheme]
    # seen, but not often or not over a long enough time to count as recurring
    emerging: list[MapTheme] = []
    candidates: list[MapCandidate]
    branches: list[Branch] = []
    moments: list[Moment] = []
    links: list[MapLink] = []
    generated_at: datetime


class Actions:
    """The state a list of actions leaves behind."""

    def __init__(self, actions: list[ThemeAction]):
        self.labels: dict[str, str] = {}
        self.retired: set[str] = set()
        self.added: dict[str, set[str]] = {}
        self._marks: dict[tuple[str, str], Effect] = {}
        self._links: dict[tuple[str, str], tuple[str, datetime]] = {}
        for action in sorted(actions, key=lambda a: a.created_at):
            theme, payload = action.theme_id, action.payload
            if action.action == "rename":
                self.labels[theme] = payload["label"]
            elif action.action == "retire":
                self.retired.add(theme)
            elif action.action == "add":
                # on a theme that was retired this only puts it back, as it was
                if theme not in self.retired or payload.get("entry_ids"):
                    self.added.setdefault(theme, set()).update(payload.get("entry_ids", []))
                if payload.get("label"):
                    self.labels.setdefault(theme, payload["label"])
                self.retired.discard(theme)
            elif action.action == "mark":
                for entry_id in payload["entry_ids"]:
                    self._marks[theme, entry_id] = payload["effect"]
            elif action.action == "link":
                # popped first so that a link drawn again goes last
                self._links.pop((theme, payload["into"]), None)
                self._links[theme, payload["into"]] = (payload["label"], action.created_at)
            elif action.action == "unlink":
                self._links.pop((theme, payload["into"]), None)

    def marks(self, theme_id: str) -> dict[str, Effect]:
        """What a person marked on the theme."""
        return {
            entry_id: effect
            for (theme, entry_id), effect in self._marks.items()
            if theme == theme_id
        }

    def links(self, shown: set[str]) -> list[MapLink]:
        """The drawn links whose two ends are both on the Map."""
        return [
            MapLink(source=source, target=target, label=label, drawn_at=at)
            for (source, target), (label, at) in self._links.items()
            if {source, target} <= shown
        ]


def sort_as_their_writer(themes_of: dict[str, set[str]], entries: list[Entry]) -> None:
    """Puts the themes a client gave an answer before those of the model and of anyone else."""
    for entry in entries:
        if entry.own_themes is not None and entry.id in themes_of:
            themes_of[entry.id] = set(entry.own_themes)


def asked_about(
    entry: Entry, themes_of: dict[str, set[str]], bank: QuestionBank | None
) -> set[str]:
    """The themes an answer's question may have brought up."""
    question = bank.get(entry.question_id) if bank else None
    # a follow-up question is about something in the answer before it. Which theme is not known, so
    # all of that answer's count as brought up
    return set(getattr(question, "targets", [])) | themes_of.get(entry.follow_up_to, set())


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
    least min_span_days apart. An answer and its follow-ups are about one moment, so they count
    as one entry there and for themes seen together. A theme the clinician added is always shown.
    """
    state = Actions(actions)
    # an entry the risk check flagged has no analysis and takes no part in the Map
    analyzed = [entry for entry in entries if entry.analysis is not None]
    analyzed.sort(key=lambda entry: entry.created_at)

    # the id of the answer each chain began with
    begun_by: dict[str, str] = {}
    for entry in analyzed:
        begun_by[entry.id] = begun_by.get(entry.follow_up_to, entry.id)

    themes_of: dict[str, set[str]] = {}
    for entry in analyzed:
        themes_of[entry.id] = set(entry.analysis.themes)
    for theme, entry_ids in state.added.items():
        for entry_id in entry_ids & themes_of.keys():
            themes_of[entry_id].add(theme)
    sort_as_their_writer(themes_of, analyzed)

    occurrences: dict[str, list[Entry]] = {}
    for entry in analyzed:
        for theme in themes_of[entry.id]:
            occurrences.setdefault(theme, []).append(entry)

    def label(theme: str) -> str:
        code = codebook.get(theme)
        return state.labels.get(theme) or (code.label if code else theme)

    def prompted(entry: Entry, theme: str) -> bool:
        return theme in asked_about(entry, themes_of, bank)

    shown: list[MapTheme] = []
    emerging: list[MapTheme] = []
    for theme, found in occurrences.items():
        if theme in state.retired:
            continue
        first, last = found[0].created_at, found[-1].created_at
        by_clinician = theme in state.added
        # the first answer that is both enough entries in and enough days after the first one
        recurring_since, begun = None, set()
        for entry in found:
            begun.add(begun_by[entry.id])
            long_enough = entry.created_at - first >= timedelta(days=min_span_days)
            if long_enough and len(begun) >= min_entries:
                recurring_since = entry.created_at
                break

        together: dict[str, list[str]] = {}
        for entry in found:
            for other in themes_of[entry.id] - {theme} - state.retired:
                # a question that asks for both themes is what put them together
                if not (prompted(entry, theme) and prompted(entry, other)):
                    together.setdefault(other, []).append(entry.id)
        code = codebook.get(theme)
        against = set(code.contradicted_by if code else [])
        asked_for = sum(prompted(entry, theme) for entry in found)
        entry_ids = [entry.id for entry in found]
        marks = state.marks(theme)
        (shown if recurring_since or by_clinician else emerging).append(
            MapTheme(
                id=theme,
                label=label(theme),
                source="clinician" if code is None and by_clinician else "codebook",
                branch=code.branch if code else None,
                count=len(found),
                prompted_count=asked_for,
                unprompted_count=len(found) - asked_for,
                first_seen=first,
                last_seen=last,
                entry_ids=entry_ids,
                passages=[
                    Passage(entry_id=e.id, created_at=e.created_at, text=excerpt(e.response))
                    for e in found
                ],
                co_occurring=[
                    CoOccurring(id=other, label=label(other), count=len(ids), entry_ids=ids)
                    for other, ids in sorted(
                        together.items(), key=lambda pair: (-len(pair[1]), pair[0])
                    )
                    if len({begun_by[entry_id] for entry_id in ids}) >= MIN_TOGETHER
                ],
                contradicting_entry_ids=[
                    entry.id
                    for entry in analyzed
                    if entry.created_at >= first and themes_of[entry.id] & against
                ],
                marks={entry_id: marks[entry_id] for entry_id in entry_ids if entry_id in marks},
                recurring_since=recurring_since,
            )
        )
    for themes in (shown, emerging):
        themes.sort(key=lambda theme: (-theme.count, -theme.last_seen.timestamp(), theme.id))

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

    moments = [
        Moment(
            entry_id=entry.id,
            created_at=entry.created_at,
            question_text=entry.question_text,
            text=excerpt(entry.response),
            client_emotion=entry.analysis.client_emotion,
            relational_episode=entry.analysis.relational_episode,
            change_talk=entry.analysis.change_talk,
            sustain_talk=entry.analysis.sustain_talk,
        )
        for entry in analyzed
    ]
    return MapResponse(
        themes=shown,
        emerging=emerging,
        candidates=candidates,
        branches=codebook.branches,
        moments=moments,
        links=state.links({theme.id for theme in shown + emerging}),
        generated_at=now or datetime.now(UTC),
    )
