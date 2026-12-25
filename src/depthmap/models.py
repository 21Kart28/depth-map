from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, field_validator

DEFAULT_CLIENT_ID = "local"
# one definition for the request body and the query strings, so they cannot drift apart
ClientId = Annotated[str, StringConstraints(min_length=1, max_length=64)]

Theme = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=60)]


def storable(text):
    # Postgres takes neither a NUL character nor half an emoji, which is what a text cut at the
    # length limit can end in, and a refused text would cost its writer the crisis lines
    if isinstance(text, str):
        return text.replace("\0", "").encode("utf-8", "ignore").decode()
    return text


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
    label: str
    covers: str


class Code(BaseModel):
    """One theme from the codebook."""

    id: str
    branch: str
    label: str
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

    client_emotion: str | None = None
    prompt_version: str
    codebook_version: str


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
    # every entry carries a client id from the start so retrieval can be scoped per client later
    client_id: str = DEFAULT_CLIENT_ID
    question_id: str
    question_text: str
    response: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    analysis: Analysis | None = None
    risk: RiskResult | None = None
    prompt_version: str
    codebook_version: str
    provider: str


class CreateEntryRequest(BaseModel):
    """Body of POST /entries."""

    question_id: str
    response: Written
    client_emotion: Annotated[str | None, Field(max_length=60), BeforeValidator(storable)] = None
    client_id: ClientId = DEFAULT_CLIENT_ID


class AskRequest(BaseModel):
    """Body of POST /ask."""

    question: Written
    client_id: ClientId = DEFAULT_CLIENT_ID


class AskReply(BaseModel):
    """What the client's earlier entries say about a question, and the entries that say it."""

    answer: str
    entries: list[Entry]


class HealthResponse(BaseModel):
    """Body of GET /health and GET /health/db."""

    status: str
    version: str
    provider: str


class FeedbackRequest(BaseModel):
    """Body of POST /feedback."""

    client_id: ClientId = DEFAULT_CLIENT_ID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Feedback(BaseModel):
    """What someone wrote about the app itself. Never analyzed."""

    client_id: str
    text: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Usage(BaseModel):
    """Body of GET /usage. A session is one client_id with at least one answer."""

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
    """Body of every error reply."""

    error: str
    detail: str
