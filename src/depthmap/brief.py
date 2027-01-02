"""What a therapist reads before a session, as ids, counts and dates. The page writes the sentences.

It is built from the answers on the client's page and nothing else, so every number here can be
counted again there. Nothing here compares one week with another or says what a count means.
"""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel

from depthmap.map import Effect, MapResponse
from depthmap.models import RelationalEpisode, ThemeKind


class PageTheme(BaseModel):
    """A theme on a client's page. A name the client gave it goes before the codebook's."""

    id: str
    label: str
    clinical: str | None
    kind: ThemeKind


class PageAnswer(BaseModel):
    """One answer a client shares, whole."""

    id: str
    created_at: datetime
    question: str
    text: str
    themes: list[str]
    # whether the client gave it a theme the model had not found. That they took one off is not
    # told: it would say that there was something the therapist is not meant to see
    sorted_by_client: bool
    # the ones of these themes that its question asks about
    asked: list[str]
    # theme to what the client said it did for them that time
    marks: dict[str, Effect]
    follow_up_to: str | None
    # worded by the model, unlike change and sustain, which are quotes from the answer. All three
    # are left out once the client has changed the themes
    moment: RelationalEpisode | None
    change: str | None
    sustain: str | None


class Again(BaseModel):
    """A theme that came up again and again: in three answers or more, over two weeks or more."""

    theme: str
    count: int
    # of those, the answers whose question asked about it. The same number: it only came up when it
    # was asked about
    asked: int
    # created_at of the newest one
    last_on: datetime
    marks: dict[Effect | Literal["unmarked"], int]
    # oldest first
    answers: list[str]


class Different(BaseModel):
    """An answer in which something went another way than a pattern, or that the client marked as
    helped."""

    answer: str
    theme: str
    why: Literal["helped", "other way"]


class Brief(BaseModel):
    """The counts behind "Before your session". A date with a time is created_at of an answer."""

    # the day of the last session, and None when the therapist has not entered one
    since: date | None
    total: int
    first_on: datetime | None
    last_on: datetime | None
    # newest first. Empty without a last session: then nothing can be called new
    new: list[str]
    # themes that no shared answer from before the last session has, and that came up without being
    # asked about. Empty when there is no such answer, or every theme would be a first
    first_themes: list[str]
    # every recurring theme of the map: the ones that are an area of life, and all others. Most
    # answers first, then fewest asked about, then newest
    recurring: list[Again]
    areas: list[Again]
    # newest first
    different: list[Different]
    # answers that tell of a moment with another person, and answers for or against a change
    moments: int
    change: int


def is_new(written: datetime, last_session: date | None) -> bool:
    """Whether an answer came after the last session. One from that same day counts: it may have
    been written in the evening, and reading it twice is better than missing it."""
    return last_session is not None and written.date() >= last_session


def came_again(page_map: MapResponse) -> list[Again]:
    """One row for each recurring theme, in the order the page lists them."""
    found = []
    for theme in page_map.themes:
        # one added by hand is on the map after a single answer
        if not theme.recurring_since:
            continue
        marks = dict.fromkeys(("helped", "hindered", "both", "neither", "unmarked"), 0)
        for entry_id in theme.entry_ids:
            marks[theme.marks.get(entry_id, "unmarked")] += 1
        found.append(
            Again(
                theme=theme.id,
                count=theme.count,
                asked=theme.prompted_count,
                last_on=theme.last_seen,
                marks=marks,
                answers=theme.entry_ids,
            )
        )
    return sorted(found, key=lambda each: (-each.count, each.asked, -each.last_on.timestamp()))


def firsts(answers: list[PageAnswer], last_session: date | None) -> list[str]:
    """Themes whose oldest answer is new and was not asked about them. answers is oldest first."""
    found, seen = [], set()
    for answer in answers:
        for theme in answer.themes:
            if theme in seen:
                continue
            seen.add(theme)
            if is_new(answer.created_at, last_session) and theme not in answer.asked:
                found.append(theme)
    return found


def went_differently(
    answers: list[PageAnswer],
    page_map: MapResponse,
    patterns: set[str],
    opposites: dict[str, list[str]],
) -> list[Different]:
    """One line for each answer that is an exception or that the client marked as helped."""
    against = {other for theme in patterns for other in opposites.get(theme, [])}
    exceptions = {
        entry_id
        for theme in page_map.themes
        if theme.id in patterns
        for entry_id in theme.contradicting_entry_ids
    }
    found = []
    for answer in reversed(answers):
        helped = [theme for theme in answer.themes if answer.marks.get(theme) == "helped"]
        other_way = answer.id in exceptions and [t for t in answer.themes if t in against]
        if helped:
            found.append(Different(answer=answer.id, theme=helped[0], why="helped"))
        elif other_way:
            found.append(Different(answer=answer.id, theme=other_way[0], why="other way"))
    return found


def build_brief(
    answers: list[PageAnswer],
    page_map: MapResponse,
    kinds: dict[str, ThemeKind],
    opposites: dict[str, list[str]],
    last_session: date | None,
) -> Brief:
    """answers is oldest first. opposites is theme to the themes that describe the opposite."""
    new = [answer.id for answer in reversed(answers) if is_new(answer.created_at, last_session)]
    rows = came_again(page_map)
    areas = [row for row in rows if kinds[row.theme] == "area"]
    patterns = {row.theme for row in rows if kinds[row.theme] == "pattern"}
    return Brief(
        since=last_session,
        total=len(answers),
        first_on=answers[0].created_at if answers else None,
        last_on=answers[-1].created_at if answers else None,
        new=new,
        first_themes=firsts(answers, last_session) if len(new) < len(answers) else [],
        recurring=[row for row in rows if row not in areas],
        areas=areas,
        different=went_differently(answers, page_map, patterns, opposites),
        moments=sum(answer.moment is not None for answer in answers),
        change=sum(bool(answer.change or answer.sustain) for answer in answers),
    )
