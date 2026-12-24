"""One answer from start to finish: the risk check, retrieval, the analysis, then storage."""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock

from depthmap.analysis import analyze
from depthmap.codebook import Codebook, load_codebook
from depthmap.config import Settings
from depthmap.models import DEFAULT_CLIENT_ID, Entry, ModelCall, Question, QuestionV2
from depthmap.prompts.analysis import ANALYSIS_PROMPT_VERSION
from depthmap.providers import EmbeddingProvider, LLMProvider
from depthmap.retrieval import best, vector_scores, word_scores
from depthmap.safety import (
    Lexicon,
    SafeResponse,
    assess,
    build_safe_response,
    load_lexicon,
    screen,
)
from depthmap.store import Repository
from depthmap.trace import TracedProvider
from depthmap.validator import Rule, load_rules

logger = logging.getLogger(__name__)

# every lookup reads these answers word by word, so thousands sent under one client id would
# slow the server down for everyone
WORD_LOOKUP_LIMIT = 200
# one at a time: 30 long lookups at once took more memory than the small host has
word_lookup = Lock()


class DailyLimitReached(Exception):
    def __init__(self):
        super().__init__("the model's daily limit is used up, it starts again at 00:00 UTC")


@dataclass
class Pipeline:
    """The services an answer passes through. The API and the CLI each build one."""

    settings: Settings
    provider: LLMProvider
    # None looks earlier entries up by the words they share with the new answer
    embedder: EmbeddingProvider | None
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

        entry = Entry(
            client_id=client_id,
            question_id=question.id,
            question_text=question.text,
            response=response,
            prompt_version=ANALYSIS_PROMPT_VERSION,
            codebook_version=self.codebook.version,
            provider=self.provider.name,
        )
        provider = TracedProvider(self.provider, entry.id)
        try:
            return self._answer(entry, provider, client_emotion)
        finally:
            self._save_calls(provider.calls)

    def _answer(
        self, entry: Entry, provider: LLMProvider, client_emotion: str | None
    ) -> Entry | SafeResponse:
        classifier = provider if self.settings.risk_classifier else None
        entry.risk = screen(entry.response, self.lexicon, classifier)
        if entry.risk.flagged:
            # stored with no analysis and no vector, so no model and no later prompt sees it
            self.repo.add(entry)
            return self.safe_response

        embedding = self.embedder.embed([entry.response])[0] if self.embedder else None
        entry.analysis = analyze(
            entry.question_text,
            entry.response,
            provider,
            self.codebook,
            self.rules,
            client_emotion,
            earlier=self.earlier_entries(entry.response, embedding, entry.client_id),
        )
        return self.repo.add(entry, embedding, self.embedder.name if self.embedder else None)

    def _save_calls(self, calls: list[ModelCall]) -> None:
        if not calls:
            return
        try:
            self.repo.add_model_calls(calls)
        except Exception:
            # losing the record must not cost someone the reply they are waiting for
            logger.exception("the record of %d model calls was not stored", len(calls))

    def may_be_shown(self, entry: Entry) -> bool:
        """Whether an earlier entry passed every part of the risk check that is on now.

        One stored before the check existed has no result, and one stored while the classifier
        was off has only half of it.
        """
        if entry.risk is None or entry.risk.flagged:
            return False
        return entry.risk.classifier == "clear" or not self.settings.risk_classifier

    def earlier_entries(
        self, response: str, embedding: list[float] | None, client_id: str
    ) -> list[Entry]:
        """The client's earlier entries to show the model next to the new answer."""
        if self.embedder:
            stored = self.repo.list_with_embeddings(client_id, self.embedder.name)
            pairs = [(entry, vector) for entry, vector in stored if self.may_be_shown(entry)]
            entries = [entry for entry, _ in pairs]
            scores = vector_scores(embedding, [vector for _, vector in pairs])
        else:
            newest = self.repo.list(client_id, limit=WORD_LOOKUP_LIMIT)
            entries = [entry for entry in newest if self.may_be_shown(entry)]
            with word_lookup:
                scores = word_scores(response, [entry.response for entry in entries])
        found = best(entries, scores, self.settings.retrieval_k, self.settings.retrieval_threshold)
        return [scored.entry for scored in found]
