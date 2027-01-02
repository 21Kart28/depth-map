from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

DEFAULT_CLIENT_ID = "local"
# whose feedback it is when it comes without a token
NOBODY = "nobody"

Theme = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


def storable(text):
    # Postgres takes neither a NUL character nor half an emoji, which is what a text cut at the
    # length limit can end in, and a refused text would cost its writer the crisis lines
    if isinstance(text, str):
        return text.replace("\0", "").encode("utf-8", "ignore").decode()
    return text


def one_line(text):
    """A name as people read it: no line break, and nothing that turns the reading direction."""
    if isinstance(text, str):
        text = storable(" ".join(text.split()))
        return "".join(c for c in text if c.isprintable() or c in JOINERS)
    return text


# not printable, and part of the spelling of names in some scripts
JOINERS = "\u200c\u200d"

# what other people see instead of the name someone signs in with
ShownName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
    BeforeValidator(one_line),
]
Written = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=5000),
    BeforeValidator(storable),
]


class Question(BaseModel):
    """One question from the bank."""

    id: str
    category: str
    text: str


class QuestionV2(BaseModel):
    """One question from the v2 bank: a framing sentence, then the question."""

    id: str
    domain: str
    mode: str
    framing: str
    text: str
    clinician_gated: bool
    schema_hooks: list[str]
    # the codes this question asks for by design, so Map can tell a theme the client raised
    # from one the question put there
    # left out of every reply: a client must not see which codes a question is fishing for
    targets: list[str] = Field(default=[], exclude=True)


class Branch(BaseModel):
    """One part of a person's life on the Map. Its codes hang off it."""

    id: str
    # the plain name, and the one on a therapist's page where that differs
    label: str
    clinical: str | None = None
    covers: str


ThemeKind = Literal["pattern", "area", "helped", "change", "feeling"]


class Code(BaseModel):
    """One theme from the codebook."""

    id: str
    branch: str
    # what sort of theme it is. An area such as work is where things happened, not a pattern
    kind: ThemeKind = "pattern"
    # the plain name, and the clinical one where that differs. No prompt has either
    label: str
    clinical: str | None = None
    definition: str
    example: str
    counter_example: str
    # codes that describe the opposite behaviour; Map lists entries with one of these as
    # evidence against the theme
    contradicted_by: list[str] = []


class ThemeConfidence(BaseModel):
    """How sure the model is about one of the themes it picked."""

    theme: str
    confidence: Literal["low", "med", "high"]


class Tone(BaseModel):
    """How the answer reads: valence from -1 to 1, arousal from 0 to 1, a few labels."""

    valence: float = Field(ge=-1, le=1)
    arousal: float = Field(ge=0, le=1)
    labels: list[Theme] = Field(max_length=3)


class RelationalEpisode(BaseModel):
    """One interaction: what the client wanted, what the other person did, what the client did."""

    wish: str
    response_of_other: str
    response_of_self: str


class AnalysisOutput(BaseModel):
    """The part of an analysis the model writes."""

    # the API only enforces the field names and types; these limits reach the model as hints
    # and are checked here when the reply comes back
    # none is allowed: a forced pick would put a false theme on the Map
    themes: list[str] = Field(max_length=4)
    candidate_themes: list[Theme] = Field(max_length=2)
    # a list, not a map from id to level: the API's schema format has no free-form keys
    theme_confidence: list[ThemeConfidence]
    tone: Tone
    relational_episode: RelationalEpisode | None
    change_talk: str | None = Field(max_length=300)
    sustain_talk: str | None = Field(max_length=300)
    reflection: str = Field(min_length=40, max_length=1200)
    follow_up_question: str = Field(min_length=10, max_length=300)

    @field_validator("follow_up_question")
    @classmethod
    def ends_with_question_mark(cls, value: str) -> str:
        if not value.rstrip().endswith("?"):
            raise ValueError("must end with a question mark")
        return value

    @field_validator("themes")
    @classmethod
    def no_repeated_theme(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("the same id twice")
        return value

    @field_validator("theme_confidence")
    @classmethod
    def one_confidence_per_theme(cls, value: list[ThemeConfidence], info) -> list[ThemeConfidence]:
        if sorted(item.theme for item in value) != sorted(info.data.get("themes", [])):
            raise ValueError("needs one item for each theme")
        return value


class Analysis(AnalysisOutput):
    """One answer's analysis as stored: the model's part plus what the app adds."""

    # None for someone with a therapist: the model writes them, and themes_only() drops them
    tone: Tone | None
    reflection: str | None = Field(min_length=40, max_length=1200)
    follow_up_question: str | None = Field(min_length=10, max_length=300)
    client_emotion: str | None = None
    prompt_version: str
    codebook_version: str

    @field_validator("follow_up_question")
    @classmethod
    def ends_with_question_mark(cls, value: str | None) -> str | None:
        return value and super().ends_with_question_mark(value)

    def themes_only(self) -> "Analysis":
        """Without what the model says to the writer, or says about how the answer sounds."""
        return self.model_copy(
            update={"tone": None, "reflection": None, "follow_up_question": None}
        )


class RiskResult(BaseModel):
    """What the check found in one entry. Written by this stage, never by the reflection model."""

    flagged: bool
    categories: list[str]
    passages: list[str]
    # the lexicon lists behind the flag, for the audit record and the false-alarm log
    lists: list[str]
    # sentences whose only match is a word too common to flag on its own
    watch: list[str]
    lexicon_version: str
    classifier: Literal["not_run", "clear", "flagged", "unusable"] = "not_run"


class Entry(BaseModel):
    """One answer to one question, stored with its analysis, or with none if it was flagged."""

    id: str = Field(default_factory=lambda: uuid4().hex)
    # the id of the person who wrote it
    client_id: str = DEFAULT_CLIENT_ID
    # a question from the bank. An answer to a follow-up question keeps the id of the one its
    # chain began with, and question_text is what was asked
    question_id: str
    question_text: str
    # the entry whose follow-up question this one answers
    follow_up_to: str | None = None
    response: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    analysis: Analysis | None = None
    # the themes its writer gave it instead. The analysis stays as it was, and these go before it
    own_themes: list[str] | None = None
    # left out of every reply: the screen must not reveal categories, and someone else could open
    # an export
    risk: RiskResult | None = Field(default=None, exclude=True)
    prompt_version: str
    codebook_version: str
    provider: str


class CreateEntryRequest(BaseModel):
    """Body of POST /entries: an answer to a question from the bank, or to the follow-up question
    of the person's own earlier entry with the id in follow_up_to."""

    question_id: str | None = None
    follow_up_to: Annotated[str, BeforeValidator(storable)] | None = None
    response: Written

    @model_validator(mode="after")
    def answers_one_question(self):
        if (self.question_id is None) == (self.follow_up_to is None):
            raise ValueError("send either question_id or follow_up_to")
        return self


class AskRequest(BaseModel):
    """Body of POST /ask."""

    question: Written


class AskReply(BaseModel):
    """What the client's earlier entries say about a question, and the entries that say it."""

    answer: str
    entries: list[Entry]


class HealthResponse(BaseModel):
    """Body of GET /health and GET /health/db."""

    status: str
    version: str
    provider: str
    # which provider reads answers for the risk check after the phrase lists, if any
    risk_check: str | None
    # the commit Render built, so a check after a deploy can wait for the new one
    commit: str | None
    # whether two real accounts can share a Map, so the page knows what to offer
    sharing: bool


class FeedbackRequest(BaseModel):
    """Body of POST /feedback."""

    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
        BeforeValidator(storable),
    ]


class Person(BaseModel):
    """A guest or an account. A guest has no username and no password."""

    id: str
    username: str | None = None
    password_hash: str | None = None
    role: Literal["client", "therapist"] = "client"
    # set only for a person made up for the example, who has no username and cannot sign in
    made_up_name: str | None = None
    # the name other people see. Without one they see the username
    name: str | None = None
    # gave the invite code
    invited: bool = False
    # accepted an invitation, also when that share has ended since
    was_client: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @property
    def is_guest(self) -> bool:
        return not (self.username or self.made_up_name)

    @property
    def shown_name(self) -> str | None:
        # in the order the stores read it in for a share
        return self.name or self.made_up_name or self.username


class Session(BaseModel):
    """One token, stored as its hash. A guest's never expires."""

    token_hash: str
    person_id: str
    expires_at: datetime | None


class GuestRequest(BaseModel):
    """Body of POST /guests."""

    # the usage counts leave a smoke guest out
    smoke: bool = False


class AccountRequest(BaseModel):
    """Body of POST /accounts."""

    username: Annotated[
        str,
        StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z0-9_-]{3,30}$"),
    ]
    # OWASP calls a password under 15 characters weak when there is no second factor
    password: Annotated[str, StringConstraints(min_length=15, max_length=200)]
    invite_code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    # an account that reads the Maps people share with it, and answers no questions itself
    therapist: bool = False
    name: ShownName | None = None


class NameRequest(BaseModel):
    """Body of PUT /me/name."""

    name: ShownName


class InviteRequest(BaseModel):
    """Body of POST /me/invite."""

    invite_code: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]


class SignInRequest(BaseModel):
    """Body of POST /sessions. A name no account can have is a wrong name, not a 422."""

    username: Annotated[
        str,
        StringConstraints(strip_whitespace=True, to_lower=True, max_length=200),
        BeforeValidator(storable),
    ]
    password: Annotated[str, StringConstraints(max_length=200)]


class Me(BaseModel):
    """Who the token belongs to, and which provider reads their answers."""

    username: str | None
    role: Literal["client", "therapist"]
    made_up_name: str | None
    # what they typed as the name other people see, if they did
    name: str | None
    provider: str
    risk_check: str | None
    answers: int
    # whether they accepted an invitation, and so answer for a therapist
    has_therapist: bool
    # whether they did once, and have not deleted their answers since
    was_client: bool


class NewMe(Me):
    """Me with a new token. The token is in no other reply and cannot be asked for again."""

    token: str


class SignedInMe(NewMe):
    """NewMe after a sign-in to an account that was there before."""

    # answers that stayed with the guest whose token came along, for the page to ask about
    guest_answers: int


class GuestToken(BaseModel):
    """Body of POST /me/guest."""

    guest_token: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class Feedback(BaseModel):
    """What someone wrote about the app itself. Never analyzed."""

    client_id: str
    text: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Usage(BaseModel):
    """A session is one guest or account with at least one answer."""

    sessions: int
    answers: int


class DayCounts(BaseModel):
    """One UTC day. Sessions are the clients that answered that day."""

    day: str
    sessions: int
    answers: int
    feedback: int


class ModelCall(BaseModel):
    """One call to a model. It holds no text."""

    # the entry's id, also when the analysis failed and no entry was stored
    answer_id: str
    # None in a row from before there were accounts
    client_id: str | None = None
    # the name of the schema the reply had to fit, which says what the call was for
    step: str
    model: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    seconds: float
    input_tokens: int
    output_tokens: int
    outcome: Literal["replied", "refused", "failed"]


class StepStats(BaseModel):
    """The calls one model got for one step."""

    step: str
    model: str
    calls: int
    # refused, cut off, timed out, or the provider was down
    failed: int
    # answers that took more than one call, because the first reply could not be used
    asked_again: int
    median_seconds: float
    # 95 of 100 calls took this long or less
    p95_seconds: float
    input_tokens: int
    output_tokens: int
    # None when the model's price is not in trace.PRICES
    dollars: float | None


class AdminStats(BaseModel):
    """Body of GET /admin/stats.

    sessions counts each client once, so it can be lower than the days added up.
    model_calls covers the newest 2,000 calls.
    """

    sessions: int
    answers: int
    feedback: int
    days: list[DayCounts]
    model_calls: list[StepStats]


class ErrorResponse(BaseModel):
    """Body of every error reply.

    From POST /entries and POST /ask it also has emergency, resources_intro and resources, the
    crisis lines of the fixed reply.
    """

    error: str
    detail: str
