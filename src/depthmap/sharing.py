"""What a therapist may read of a client's answers. No route is defined here.

An answer reaches the therapist when two things are true: every theme on it is shared, and the
client shared this answer with this therapist. The themes are the ones of the analysis, or the ones
the client gave it instead. Only those answers, with the changes the client made to shared themes,
go into compute() and into the brief. So no count, quote, link or date on the therapist's page can
come from anything else, and neither can its version, which is made from the page.
"""

import hashlib
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    field_validator,
)

from depthmap.brief import Brief, PageAnswer, PageTheme, build_brief
from depthmap.codebook import Codebook
from depthmap.map import (
    Actions,
    MapResponse,
    ThemeAction,
    asked_about,
    compute,
    sort_as_their_writer,
)
from depthmap.models import Entry, Theme, storable
from depthmap.questions import QuestionBank
from depthmap.safety import CrisisLines, SafeResponse

# how long an invitation can be accepted after it was made
CODE_DAYS = 7
# how long the other one of the two reads that a share has ended
ENDED_DAYS = 30

EndedBy = Literal["client", "therapist"]

Line = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=500),
    BeforeValidator(storable),
]
Code = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    BeforeValidator(storable),
]


class Invitation(BaseModel):
    """A code one therapist made for one client. It is gone once the code was used."""

    id: str
    therapist_id: str
    # the sha256 of the code
    code_hash: str
    # what the client should do in an emergency between sessions, in the therapist's words
    emergency: str
    created_at: datetime
    # the store reads these from the people table
    therapist_name: str | None = None
    therapist_made_up: bool = False


class Share(BaseModel):
    """What one client lets one therapist read, and what the two tell each other meanwhile."""

    id: str
    client_id: str
    therapist_id: str
    themes: list[str] = []
    # the ids of the answers the client shared, one by one. It can hold an answer with a theme that
    # was taken back since: both are asked each time
    released: list[str] = []
    emergency: str
    # which text the client said yes to, and when
    consent_version: str
    created_at: datetime
    # typed in by the therapist
    last_session_on: date | None = None
    next_session_on: date | None = None
    agreed: str | None = None
    agreed_at: datetime | None = None
    # what the client wants to talk about. It went through the risk check
    agenda: str | None = None
    agenda_at: datetime | None = None
    # when the risk check held a line back, until the next one is sent. Only the client reads it
    unsent_agenda_at: datetime | None = None
    # the three below are not stored with the share: the store reads them from the people table
    client_name: str | None = None
    therapist_name: str | None = None
    client_made_up: bool = False


class EndedShare(BaseModel):
    """What is left of a share that one of the two ended. Nothing that was in it."""

    id: str
    client_id: str
    therapist_id: str
    ended_by: EndedBy
    ended_at: datetime
    # from the people table, so none is left of someone who deleted their account
    client_name: str
    therapist_name: str
    client_made_up: bool


class View(BaseModel):
    """One time a therapist opened a client's page."""

    client_id: str
    therapist_id: str
    # kept as text, so the log still names the therapist after their account is gone
    therapist_name: str
    # what the share held at that moment
    themes: list[str]
    created_at: datetime


# what comes in


class InvitationRequest(BaseModel):
    """Body of POST /therapist/invitations."""

    emergency: Line
    # the therapist told the client that this is optional, that an AI company reads the answers and
    # that saying no changes nothing about their care
    told: Literal[True]


class AcceptRequest(BaseModel):
    """Body of POST /me/therapist."""

    code: Code
    # the version of the text that the page showed before the last yes
    consent_version: Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class ShareRequest(BaseModel):
    """Body of PUT /me/shares/{id}. An empty list shares nothing."""

    themes: list[Theme] = Field(max_length=60)

    @field_validator("themes")
    @classmethod
    def no_repeated_theme(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("the same theme twice")
        return value


class ReleaseRequest(BaseModel):
    """Body of PUT /me/shares/{id}/answers."""

    entry_id: Code
    released: bool


class SortRequest(BaseModel):
    """Body of PUT /entries/{id}/themes. null goes back to what the model found."""

    # as many as the model may give an answer
    themes: list[Theme] | None = Field(max_length=4)

    @field_validator("themes")
    @classmethod
    def no_repeated_theme(cls, value: list[str] | None) -> list[str] | None:
        if value and len(set(value)) != len(value):
            raise ValueError("the same theme twice")
        return value


class AgendaRequest(BaseModel):
    """Body of PUT /me/shares/{id}/agenda. No text takes the line back."""

    text: Line | None


class SessionsRequest(BaseModel):
    """Body of PUT /therapist/clients/{id}. What is left out stays as it is, and null clears it."""

    last_session_on: date | None = None
    next_session_on: date | None = None
    agreed: Line | None = None

    @field_validator("last_session_on", "next_session_on")
    @classmethod
    def near(cls, value: date | None) -> date | None:
        # a typing mistake such as 0206 would count every answer as new, or none
        if value and not 2020 <= value.year <= 2100:
            raise ValueError("a year between 2020 and 2100")
        return value


# what goes out


class InvitationOut(BaseModel):
    """An invitation that nobody has accepted. Whether the client opened it or said no is not known
    here, on purpose."""

    id: str
    emergency: str
    created_at: datetime
    expires_at: datetime


class NewInvitation(InvitationOut):
    """An invitation with its code. The code is in no other reply and cannot be asked for again."""

    code: str


class OpenInvitation(BaseModel):
    """Body of GET /invitations/{code}."""

    therapist: str
    made_up: bool
    # what the therapist says to do in an emergency between sessions
    emergency: str
    expires_at: datetime


class ThemeChoice(BaseModel):
    """A theme a client could share, and how many of their answers have it."""

    id: str
    label: str
    clinical: str | None
    answers: int


class ShareOut(BaseModel):
    """One share as the client sees it."""

    id: str
    # the name the therapist chose for clients to see
    therapist: str
    themes: list[str]
    released: list[str]
    # the ids of the answers it shows right now
    shown: list[str]
    emergency: str
    # the client said yes to this version of the text, at created_at
    consent_version: str
    created_at: datetime
    last_session_on: date | None
    next_session_on: date | None
    agreed: str | None
    agreed_at: datetime | None
    agenda: str | None
    agenda_at: datetime | None
    # when a line was held back. Gone with the next line, or when the session it was for has been
    unsent_agenda_at: datetime | None


class EndedByTherapist(BaseModel):
    therapist: str
    ended_at: datetime


class ViewOut(BaseModel):
    therapist: str
    viewed_at: datetime
    themes: list[str]


class MySharing(BaseModel):
    """Body of GET /me/sharing."""

    # whether this person may accept an invitation
    allowed: bool
    choices: list[ThemeChoice]
    shares: list[ShareOut]
    # the ones a therapist ended in the last 30 days, oldest first
    ended: list[EndedByTherapist]
    views: list[ViewOut]


class AgendaReply(BaseModel):
    """Body of PUT /me/shares/{id}/agenda."""

    sent: bool
    # flagged: the therapist has neither this line nor an earlier one. not_checked: the risk check
    # could not run, so this line went nowhere, and an earlier one stays
    reason: Literal["sent", "cleared", "flagged", "not_checked"]
    # the line the therapist can read now
    agenda: str | None
    agenda_at: datetime | None
    # the same as on the share from now on
    unsent_agenda_at: datetime | None
    # the fixed reply to a flagged line
    safe_response: SafeResponse | None = None
    # with a line that was not sent, unless the client cleared it
    lines: CrisisLines | None = None


class ClientRow(BaseModel):
    """One client in a therapist's list. The share's id stands for the client."""

    share_id: str
    name: str
    made_up: bool
    last_session_on: date | None
    next_session_on: date | None
    # answers the client shares, and those of them from after the last session
    answers: int
    new_answers: int
    # stopped: the client has ended it, and the page is gone. The row stays for 30 days
    state: Literal["sharing", "nothing_shared", "stopped"]
    stopped_on: datetime | None = None
    # the version of this client's page, and None once it is gone
    version: str | None


class Sessions(BaseModel):
    """Body of the reply to PUT /therapist/clients/{id}."""

    last_session_on: date | None
    next_session_on: date | None
    agreed: str | None
    agreed_at: datetime | None
    # gone when the session it was for has been
    agenda: str | None
    agenda_at: datetime | None
    # counted again, because a new last session changes what is new. It has no answer's text in it,
    # so this reply is not a reading for the log
    brief: Brief
    version: str


class ClientPage(BaseModel):
    """A client as their therapist reads them, and as the client can look at it first."""

    share_id: str
    name: str
    made_up: bool
    last_session_on: date | None
    next_session_on: date | None
    agreed: str | None
    agreed_at: datetime | None
    # None when there is no line, and also when one was flagged
    agenda: str | None
    agenda_at: datetime | None
    # the ones on the answers below, most answers first
    themes: list[PageTheme]
    # oldest first
    answers: list[PageAnswer]
    brief: Brief
    map: MapResponse
    # another one as soon as anything else on this page is another, and only then. So it tells a
    # page that is open when to read again, and nothing about answers that are not shared
    version: str


class DemoPerson(BaseModel):
    name: str
    token: str


class Demo(BaseModel):
    """Body of POST /demo: the tokens of one set of made-up people."""

    # what the ids of this set begin with. Without it they are the ids in the page's own copy
    prefix: str
    therapist: DemoPerson
    clients: list[DemoPerson]


def may_share(client_made_up: bool, therapist_made_up: bool, sharing: bool) -> bool:
    """Made-up people share with each other, and real accounts only when the setting is on."""
    if client_made_up or therapist_made_up:
        return client_made_up and therapist_made_up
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
    sort_as_their_writer(found, entries)
    return found


def shared_entries(
    entries: list[Entry], actions: list[ThemeAction], themes: set[str]
) -> list[Entry]:
    """The answers a share with these themes could show, before the client is asked about each."""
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


def shown_entries(share: Share, entries: list[Entry], actions: list[ThemeAction]) -> list[Entry]:
    """The answers a share shows: the ones the client shared, as far as the themes allow it."""
    # left out before the rule above runs, so a follow-up needs the answer before it shared too
    released = set(share.released)
    chosen = [entry for entry in entries if entry.id in released]
    return shared_entries(chosen, actions, set(share.themes))


def uncovered(
    share: Share,
    entries: list[Entry],
    actions: list[ThemeAction],
    entry_id: str,
    themes: list[str] | None,
) -> list[str]:
    """The answers that would come in sight only because this one gets these themes. A client who
    sorts an answer has not asked for that, so the sharing of each is taken back with it."""
    sorted_ones = [
        entry.model_copy(update={"own_themes": themes}) if entry.id == entry_id else entry
        for entry in entries
    ]
    seen = {entry.id for entry in shown_entries(share, entries, actions)}
    return [
        entry.id for entry in shown_entries(share, sorted_ones, actions) if entry.id not in seen
    ]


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
    # a candidate is the model's phrase for something no theme covers, so nobody chose to share it,
    # and the word for the feeling is a guess at how someone felt
    moments = [moment.model_copy(update={"client_emotion": None}) for moment in result.moments]
    return result.model_copy(update={"candidates": [], "moments": moments})


def label_of(theme: str, labels: dict[str, str], codebook: Codebook) -> str:
    code = codebook.get(theme)
    return labels.get(theme) or (code.label if code else theme)


def clinical_name(theme: str, codebook: Codebook) -> str | None:
    code = codebook.get(theme)
    return code.clinical if code else None


def choices(
    entries: list[Entry], actions: list[ThemeAction], codebook: Codebook
) -> list[ThemeChoice]:
    """Every theme on a person's answers, the one on most answers first."""
    labels = Actions(actions).labels
    counts = Counter(theme for themes in themes_on(entries, actions).values() for theme in themes)
    found = [
        ThemeChoice(
            id=theme,
            label=label_of(theme, labels, codebook),
            clinical=clinical_name(theme, codebook),
            answers=answers,
        )
        for theme, answers in counts.items()
    ]
    return sorted(found, key=lambda choice: (-choice.answers, choice.id))


def invitation_out(invitation: Invitation) -> InvitationOut:
    return InvitationOut(
        **invitation.model_dump(include={"id", "emergency", "created_at"}),
        expires_at=invitation.created_at + timedelta(days=CODE_DAYS),
    )


def still_unsent(share: Share, today: date) -> datetime | None:
    """When a line was held back, as long as the session it was for is still ahead."""
    at, session = share.unsent_agenda_at, share.next_session_on
    # the date of a last session clears it in the store
    return None if at and session and at.date() <= session < today else at


def share_out(
    share: Share, entries: list[Entry], actions: list[ThemeAction], today: date
) -> ShareOut:
    return ShareOut(
        **share.model_dump(include=ShareOut.model_fields.keys() - {"unsent_agenda_at"}),
        therapist=share.therapist_name,
        shown=[entry.id for entry in shown_entries(share, entries, actions)],
        unsent_agenda_at=still_unsent(share, today),
    )


def view_out(view: View) -> ViewOut:
    return ViewOut(therapist=view.therapist_name, viewed_at=view.created_at, themes=view.themes)


def client_row(page: ClientPage) -> ClientRow:
    """A line of the list, made from the page and nothing else."""
    return ClientRow(
        **page.model_dump(include=ClientRow.model_fields.keys() - {"answers"}),
        answers=len(page.answers),
        new_answers=len(page.brief.new),
        state="sharing" if page.answers else "nothing_shared",
    )


def stopped_row(ended: EndedShare) -> ClientRow:
    return ClientRow(
        share_id=ended.id,
        name=ended.client_name,
        made_up=ended.client_made_up,
        last_session_on=None,
        next_session_on=None,
        answers=0,
        new_answers=0,
        state="stopped",
        stopped_on=ended.ended_at,
        version=None,
    )


def in_their_writers_words(entry: Entry) -> Entry:
    """An answer without the sentences of the model, where the client has changed its themes. They
    were made with the themes, and whoever says that one does not fit means these too."""
    if entry.own_themes is None:
        return entry
    gone = {"relational_episode": None, "change_talk": None, "sustain_talk": None}
    return entry.model_copy(update={"analysis": entry.analysis.model_copy(update=gone)})


def page_answer(
    entry: Entry, themes_of: dict[str, set[str]], state: Actions, bank: QuestionBank | None
) -> PageAnswer:
    found = entry.analysis
    # in the order the model gave them, then the ones added by hand
    themes = [*found.themes, *sorted(themes_of[entry.id] - set(found.themes))]
    themes = [theme for theme in themes if theme in themes_of[entry.id] - state.retired]
    asked = asked_about(entry, themes_of, bank)
    marks = {theme: state.marks(theme).get(entry.id) for theme in themes}
    return PageAnswer(
        id=entry.id,
        created_at=entry.created_at,
        question=entry.question_text,
        text=entry.response,
        themes=themes,
        sorted_by_client=bool(set(entry.own_themes or ()) - set(found.themes)),
        # only the ones on the answer: another would name a theme that may not be shared
        asked=[theme for theme in themes if theme in asked],
        marks={theme: effect for theme, effect in marks.items() if effect},
        follow_up_to=entry.follow_up_to,
        moment=found.relational_episode,
        change=found.change_talk,
        sustain=found.sustain_talk,
    )


def client_page(
    share: Share,
    entries: list[Entry],
    actions: list[ThemeAction],
    codebook: Codebook,
    bank: QuestionBank | None,
    now: datetime | None = None,
) -> ClientPage:
    """What the therapist of a share gets, from all of the client's answers and changes."""
    shown = sorted(shown_entries(share, entries, actions), key=lambda entry: entry.created_at)
    shown = [in_their_writers_words(entry) for entry in shown]
    themes = set(share.themes)
    kept = shared_actions(actions, themes, {entry.id for entry in shown})
    page_map = shared_map(shown, kept, themes, codebook, bank, now=now)
    themes_of, state = themes_on(shown, kept), Actions(kept)
    answers = [page_answer(entry, themes_of, state, bank) for entry in shown]
    found = []
    for theme in sorted(page_map.themes + page_map.emerging, key=lambda theme: -theme.count):
        code = codebook.get(theme.id)
        found.append(
            PageTheme(
                id=theme.id,
                label=theme.label,
                clinical=code.clinical if code else None,
                kind=code.kind if code else "pattern",
            )
        )
    page = ClientPage(
        **share.model_dump(include=ClientPage.model_fields.keys() - {"themes"}),
        share_id=share.id,
        name=share.client_name,
        made_up=share.client_made_up,
        themes=found,
        answers=answers,
        brief=build_brief(
            answers,
            page_map,
            {theme.id: theme.kind for theme in found},
            {code.id: code.contradicted_by for code in codebook.codes},
            share.last_session_on,
        ),
        map=page_map,
        version="",
    )
    # without the one thing on it that is another each time it is made
    content = page.model_dump_json(exclude={"map": {"generated_at"}})
    return page.model_copy(update={"version": hashlib.sha256(content.encode()).hexdigest()[:16]})
