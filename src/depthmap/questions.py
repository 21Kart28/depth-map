import json
from collections import Counter
from collections.abc import Callable, Collection
from importlib import resources

from depthmap.models import Analysis, Question, QuestionV2

DOMAINS = {
    "relationship-episode",
    "situated-thought",
    "avoidance",
    "functioning",
    "emotion-in-context",
    "change-sustain",
    "went-well",
}
MODES = {"disclosure", "concrete", "positive"}

# never asked of someone with a therapist, until a therapist can turn them on: they can bring up
# drinking or self-harm, or a relationship that is not safe, with nobody there when they do. The
# last one argues with the thought it asks for
NOT_BETWEEN_SESSIONS = {"avoid-02", "rel-ep-02", "change-02", "thought-04", "thought-02"}


# what a client is asked first, because the other questions ask for more at once
FIRST = ("well-01", "func-02")


def easy_question(history: list[str], skip: Collection[str]) -> str | None:
    """The id of the next easy question, for a client with fewer answers than there are of them."""
    if len(history) >= len(FIRST):
        return None
    return next((each for each in FIRST if each not in history and each not in skip), None)


class QuestionBank:
    def __init__(self, questions: list[Question] | list[QuestionV2]):
        self.questions = questions
        self._by_id = {q.id: q for q in questions}

    def get(self, question_id: str) -> Question | QuestionV2 | None:
        return self._by_id.get(question_id)

    def next(
        self,
        history: list[str],
        enabled_gated: bool = False,
        pinned_id: str | None = None,
        skip: Collection[str] = (),
        never: Collection[str] = (),
    ) -> Question | QuestionV2:
        """Pick the next question from the ids answered so far, oldest first.

        One in skip is left out, unless that leaves none. One in never is left out always.
        """
        if pinned_id is not None:
            return self._by_id[pinned_id]
        questions = [q for q in self.questions if q.id not in never]
        # min() returns the first of several equal items, so ties go in file order
        return min(self.allowed(questions, history, enabled_gated, skip), key=self.order(history))

    def allowed(
        self, questions: list, history: list[str], enabled_gated: bool, skip: Collection[str]
    ) -> list:
        return [q for q in questions if q.id not in skip] or questions

    def order(self, history: list[str]) -> Callable:
        counts = Counter(history)
        return lambda q: counts[q.id]


class QuestionBankV2(QuestionBank):
    def allowed(
        self,
        questions: list[QuestionV2],
        history: list[str],
        enabled_gated: bool,
        skip: Collection[str],
    ) -> list[QuestionV2]:
        ungated = [q for q in questions if enabled_gated or not q.clinician_gated]
        ungated = [q for q in ungated if q.id not in skip] or ungated
        # the last id can be missing from this bank when the history was written on another one
        last = self.get(history[-1]) if history else None
        if last is None:
            return ungated
        rotated = [
            q
            for q in ungated
            if q.domain != last.domain and not (q.mode == last.mode == "disclosure")
        ]
        # a bank too small to rotate still has to return something
        return rotated or ungated

    def order(self, history: list[str]) -> Callable:
        counts = Counter(history)
        modes = Counter(q.mode for q in self.questions)
        answered = Counter(q.mode for q in map(self.get, history) if q)
        # the least answered question, from the mode with the smallest part of it answered. In file
        # order the first positive one came 19th
        return lambda q: (counts[q.id], answered[q.mode] / modes[q.mode])


def parse_questions_v2(data: dict) -> list[QuestionV2]:
    """Check the shape of a v2 bank and build its questions, naming the one that is wrong."""
    questions = []
    seen = set()
    for item in data["questions"]:
        question_id = item["id"]
        if question_id in seen:
            raise ValueError(f"question {question_id}: duplicate id")
        seen.add(question_id)
        if item.get("domain") not in DOMAINS:
            raise ValueError(f"question {question_id}: unknown domain {item.get('domain')!r}")
        if item.get("mode") not in MODES:
            raise ValueError(f"question {question_id}: unknown mode {item.get('mode')!r}")
        for hook in item["schema_hooks"]:
            if hook not in Analysis.model_fields:
                raise ValueError(f"question {question_id}: unknown schema hook {hook!r}")
        questions.append(
            QuestionV2(
                id=question_id,
                domain=item["domain"],
                mode=item["mode"],
                framing=item["framing"],
                text=item["question"],
                clinician_gated=item["clinician_gated"],
                schema_hooks=item["schema_hooks"],
                targets=item.get("targets", []),
            )
        )
    return questions


def check_targets(questions: list[QuestionV2], code_ids: list[str]) -> None:
    """Every code a question targets has to exist in the codebook it is used with."""
    known = set(code_ids)
    for question in questions:
        for target in question.targets:
            if target not in known:
                raise ValueError(f"question {question.id}: unknown target code {target!r}")


def load_bank(version: str) -> QuestionBank:
    data = resources.files("depthmap") / "data"
    if version == "v2":
        items = json.loads((data / "questions.v2.json").read_text(encoding="utf-8"))
        return QuestionBankV2(parse_questions_v2(items))
    items = json.loads((data / "questions.json").read_text(encoding="utf-8"))
    return QuestionBank([Question(**item) for item in items])
