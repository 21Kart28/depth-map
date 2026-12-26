"""One answer from start to finish: the risk check, retrieval, the analysis, then storage."""

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock

from depthmap.analysis import analyze
from depthmap.ask import ALL_CHARACTERS, ALL_ENTRIES, ENTRIES_SHOWN, ask
from depthmap.codebook import Codebook, load_codebook
from depthmap.config import Settings
from depthmap.models import (
    DEFAULT_CLIENT_ID,
    AskReply,
    Entry,
    ModelCall,
    Question,
    QuestionV2,
    RiskResult,
)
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
from depthmap.trace import PRICES, TracedProvider, cost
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


class BudgetReached(Exception):
    def __init__(self):
        super().__init__("the model's budget for this month is used up")


class QuestionGone(Exception):
    """The answer a follow-up question was about was deleted while the new answer was read."""


class FlaggedNotStored(Exception):
    """A flagged text could not be stored, so the fixed reply, which says it was, cannot be sent."""


@dataclass
class Pipeline:
    """The services an answer passes through."""

    settings: Settings
    provider: LLMProvider
    # None shows the model no earlier entries but the one a follow-up answers, and /ask looks
    # them up by the words they share with the question
    embedder: EmbeddingProvider | None
    repo: Repository
    codebook: Codebook = field(default_factory=load_codebook)
    rules: list[Rule] = field(default_factory=load_rules)
    lexicon: Lexicon = field(default_factory=load_lexicon)
    # reads answers for the risk check and nothing else, when the provider above is the keyword
    # program; it rests once the month's spending reaches its budget
    checker: LLMProvider | None = None
    checker_budget: float | None = None

    def __post_init__(self):
        # built once at startup, so a broken template stops the app instead of failing the
        # person the reply is for
        self.safe_response = build_safe_response(
            self.settings.review_latency, self.settings.emergency_instructions
        )
        # counting an unknown price as zero would leave the budget open without a word
        if self.settings.monthly_budget is not None:
            model, service = self.provider.model, self.settings.embedding_provider
            if self.provider.name == "anthropic" and model not in PRICES:
                raise ValueError(
                    f"DEPTHMAP_MONTHLY_BUDGET needs the price of {model}: add it to PRICES in"
                    " src/depthmap/trace.py"
                )
            if service in ("openai", "voyage"):
                raise ValueError(
                    f"DEPTHMAP_MONTHLY_BUDGET cannot count what {service} charges: unset one"
                )

    @property
    def risk_reader(self) -> str | None:
        """The provider that reads answers for the risk check, so the page can name it."""
        if self.checker:
            return self.checker.name
        return self.provider.name if self.settings.risk_classifier else None

    def phrase_lists_flag(self, response: str) -> bool:
        """The offline half of the risk check, which no limit may turn away."""
        return assess(response, self.lexicon).flagged

    def submit(
        self,
        question: Question | QuestionV2,
        response: str,
        client_id: str = DEFAULT_CLIENT_ID,
        follow_up_to: str | None = None,
    ) -> Entry | SafeResponse:
        """Check, analyze and store one answer. A flagged answer gets the fixed reply instead.

        follow_up_to is the entry the question came from, when it is not from the bank.
        """
        self._claim_place(response)
        entry = self._new_entry(client_id, question.id, question.text, response)
        entry.follow_up_to = follow_up_to
        provider = TracedProvider(self.provider, entry.id, client_id)
        try:
            return self._answer(entry, provider)
        finally:
            self._save_calls(provider.calls)

    def flags(self, response: str, client_id: str) -> bool:
        """The whole risk check for an answer that cannot be stored, as its question is gone."""
        self._claim_place(response)
        entry = self._new_entry(client_id, "", "", response)
        provider = TracedProvider(self.provider, entry.id, client_id)
        try:
            return self._read_risk(entry, provider).flagged
        finally:
            self._save_calls(provider.calls)

    def ask(self, question: str, client_id: str = DEFAULT_CLIENT_ID) -> AskReply | SafeResponse:
        """Answer a question about the client's earlier entries. A flagged one is not answered."""
        self._claim_place(question)
        entry = self._new_entry(client_id, "ask", "A question about earlier answers", question)
        provider = TracedProvider(self.provider, entry.id, client_id)
        try:
            if self._check_risk(entry, provider):
                return self.safe_response
            found = self.all_entries(client_id)
            if found is None:
                embedding = self.embedder.embed([question])[0] if self.embedder else None
                # no threshold: the model reads what is found and says when it settles nothing
                found = self.closest(question, embedding, client_id, ENTRIES_SHOWN, threshold=-1.0)
            if not found:
                return AskReply(answer="No earlier answers can be searched.", entries=[])
            output = ask(question, found, provider, self.rules)
        finally:
            self._save_calls(provider.calls)
        used = [entry for entry in found if entry.id in output.entry_ids]
        return AskReply(answer=output.answer, entries=sorted(used, key=lambda e: e.created_at))

    def _claim_place(self, text: str) -> None:
        """Count one use of the model against the day's limit, if the month's budget has room."""
        if self.phrase_lists_flag(text):
            return
        budget, limit = self.settings.monthly_budget, self.settings.daily_model_answers
        today = datetime.now(UTC).date().isoformat()
        if budget is not None and self.repo.spending(today[:7]) >= budget:
            raise BudgetReached
        # claimed before the first model call and once per answer: the second half of the risk
        # check is a model call too, and an answer must not lose it halfway
        if limit and not self.repo.claim_model_answer(today, limit):
            raise DailyLimitReached

    def _new_entry(self, client_id: str, question_id: str, question: str, response: str) -> Entry:
        return Entry(
            client_id=client_id,
            question_id=question_id,
            question_text=question,
            response=response,
            prompt_version=ANALYSIS_PROMPT_VERSION,
            codebook_version=self.codebook.version,
            provider=self.provider.name,
        )

    def _check_risk(self, entry: Entry, provider: LLMProvider) -> bool:
        """Whether the risk check flags what was written. A flagged text is stored here."""
        entry.risk = self._read_risk(entry, provider)
        if entry.risk.flagged:
            # stored with no analysis and no vector, so no model and no later prompt sees it
            try:
                self.repo.add(entry)
            except Exception as error:
                raise FlaggedNotStored from error
        return entry.risk.flagged

    def _read_risk(self, entry: Entry, provider: LLMProvider) -> RiskResult:
        if self.checker:
            return self._check_with_checker(entry)
        classifier = provider if self.settings.risk_classifier else None
        return screen(entry.response, self.lexicon, classifier)

    def _check_with_checker(self, entry: Entry) -> RiskResult:
        result = assess(entry.response, self.lexicon)
        month = datetime.now(UTC).strftime("%Y-%m")
        if result.flagged:
            return result
        if self.checker_budget is not None and self.repo.spending(month) >= self.checker_budget:
            # the phrase lists alone, as without a checker: refusing every guest until the next
            # month would close the site
            logger.warning("the risk check's share of the month's budget is used up")
            return result
        checker = TracedProvider(self.checker, entry.id, entry.client_id)
        try:
            return screen(entry.response, self.lexicon, checker)
        finally:
            self._save_calls(checker.calls)

    def _answer(self, entry: Entry, provider: LLMProvider) -> Entry | SafeResponse:
        if self._check_risk(entry, provider):
            return self.safe_response

        embedding = self.embedder.embed([entry.response])[0] if self.embedder else None
        places = self.settings.retrieval_k
        # by meaning or not at all: every score was made without earlier entries, and of those
        # that shared words found, about 1 in 8 was relevant
        earlier = []
        if self.embedder:
            threshold = self.settings.retrieval_threshold
            earlier = self.closest(entry.response, embedding, entry.client_id, places, threshold)
        followed = entry.follow_up_to
        if places and followed and followed not in {found.id for found in earlier}:
            # the question makes no sense without the answer it was about
            before = self.repo.get(followed)
            if before and before.client_id == entry.client_id and self.may_be_shown(before):
                earlier = [*earlier[: places - 1], before]
        entry.analysis = analyze(
            entry.question_text,
            entry.response,
            provider,
            self.codebook,
            self.rules,
            earlier=earlier,
        )
        # the question is made from that answer, so it does not outlive it
        if followed and self.repo.get(followed) is None:
            raise QuestionGone
        return self.repo.add(entry, embedding, self.embedder.name if self.embedder else None)

    def _save_calls(self, calls: list[ModelCall]) -> None:
        if not calls:
            return
        dollars = sum(cost(call) or 0 for call in calls)
        try:
            # first and on its own: someone who deleted themselves meanwhile leaves no record of
            # the calls, but the money is spent
            if dollars:
                self.repo.add_spending(calls[0].created_at.strftime("%Y-%m"), dollars)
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
        if entry.provider == "fake" and self.provider.name != "fake":
            # written before the invite code, and the page says the model does not use it
            return False
        return entry.risk.classifier == "clear" or not self.settings.risk_classifier

    def all_entries(self, client_id: str) -> list[Entry] | None:
        """Every earlier entry a model may see, or None when that is too much to read at once."""
        newest = self.repo.list(client_id, limit=ALL_ENTRIES + 1)
        entries = [entry for entry in newest if self.may_be_shown(entry)]
        size = sum(len(entry.response) for entry in entries)
        return None if len(newest) > ALL_ENTRIES or size > ALL_CHARACTERS else entries

    def closest(
        self, text: str, embedding: list[float] | None, client_id: str, k: int, threshold: float
    ) -> list[Entry]:
        """The client's earlier entries that a model may see and that are most like the text."""
        if self.embedder:
            stored = self.repo.list_with_embeddings(client_id, self.embedder.name)
            pairs = [(entry, vector) for entry, vector in stored if self.may_be_shown(entry)]
            entries = [entry for entry, _ in pairs]
            scores = vector_scores(embedding, [vector for _, vector in pairs])
        else:
            newest = self.repo.list(client_id, limit=WORD_LOOKUP_LIMIT)
            entries = [entry for entry in newest if self.may_be_shown(entry)]
            with word_lookup:
                scores = word_scores(text, [entry.response for entry in entries])
        return [scored.entry for scored in best(entries, scores, k, threshold)]
