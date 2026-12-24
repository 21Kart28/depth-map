"""One answer from start to finish: the risk check, retrieval, the analysis, then storage."""

from dataclasses import dataclass, field
from datetime import UTC, datetime

from depthmap.analysis import analyze
from depthmap.codebook import Codebook, load_codebook
from depthmap.config import Settings
from depthmap.models import DEFAULT_CLIENT_ID, Entry, Question, QuestionV2
from depthmap.prompts.analysis import ANALYSIS_PROMPT_VERSION
from depthmap.providers import EmbeddingProvider, LLMProvider
from depthmap.retrieval import retrieve
from depthmap.safety import (
    Lexicon,
    SafeResponse,
    assess,
    build_safe_response,
    load_lexicon,
    screen,
)
from depthmap.store import Repository
from depthmap.validator import Rule, load_rules


class DailyLimitReached(Exception):
    def __init__(self):
        super().__init__("the model's daily limit is used up, it starts again at 00:00 UTC")


@dataclass
class Pipeline:
    """The services an answer passes through. The API and the CLI each build one."""

    settings: Settings
    provider: LLMProvider
    embedder: EmbeddingProvider
    repo: Repository
    codebook: Codebook = field(default_factory=load_codebook)
    rules: list[Rule] = field(default_factory=load_rules)
    lexicon: Lexicon = field(default_factory=load_lexicon)

    def __post_init__(self):
        # built once at startup, so a broken template stops the app instead of failing the
        # person the reply is for
        self.safe_response = build_safe_response(
            self.settings.review_latency, self.settings.emergency_instructions
        )

    def phrase_lists_flag(self, response: str) -> bool:
        """The offline half of the risk check, which no limit may turn away."""
        return assess(response, self.lexicon).flagged

    def submit(
        self,
        question: Question | QuestionV2,
        response: str,
        client_id: str = DEFAULT_CLIENT_ID,
        client_emotion: str | None = None,
    ) -> Entry | SafeResponse:
        """Check, analyze and store one answer. A flagged answer gets the fixed reply instead."""
        limit = self.settings.daily_model_answers
        today = datetime.now(UTC).date().isoformat()
        # claimed before the first model call and once per answer: the second half of the risk
        # check is a model call too, and an answer must not lose it halfway
        if (
            limit
            and not self.phrase_lists_flag(response)
            and not self.repo.claim_model_answer(today, limit)
        ):
            raise DailyLimitReached

        classifier = self.provider if self.settings.risk_classifier else None
        risk = screen(response, self.lexicon, classifier)
        entry = Entry(
            client_id=client_id,
            question_id=question.id,
            question_text=question.text,
            response=response,
            risk=risk,
            prompt_version=ANALYSIS_PROMPT_VERSION,
            codebook_version=self.codebook.version,
            provider=self.provider.name,
        )
        if risk.flagged:
            # stored with no analysis and no vector, so no model and no later prompt sees it
            self.repo.add(entry)
            return self.safe_response

        (embedding,) = self.embedder.embed([response])
        found = retrieve(
            embedding,
            self.repo.list_with_embeddings(client_id, self.embedder.name),
            k=self.settings.retrieval_k,
            threshold=self.settings.retrieval_threshold,
        )
        entry.analysis = analyze(
            question.text,
            response,
            self.provider,
            self.codebook,
            self.rules,
            client_emotion,
            earlier=[scored.entry for scored in found],
        )
        return self.repo.add(entry, embedding, self.embedder.name)
