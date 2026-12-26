import logging
from collections.abc import Sequence

from pydantic import ValidationError

from depthmap.codebook import Codebook
from depthmap.models import Analysis, AnalysisOutput, Entry
from depthmap.prompts.analysis import (
    ANALYSIS_PROMPT_VERSION,
    build_system_prompt,
    build_user_prompt,
)
from depthmap.providers.base import LLMProvider
from depthmap.safety.classifier import squeeze
from depthmap.validator import Rule, Violation, find_violations, find_wording

logger = logging.getLogger(__name__)


class AnalysisParseError(Exception):
    def __init__(self, raw: str, problems: list[str]):
        super().__init__("; ".join(problems))
        self.raw = raw
        self.problems = problems


class AnalysisValidationError(Exception):
    def __init__(self, raw: str, violations: list[Violation]):
        super().__init__("; ".join(f"{v.rule_id}: {v.message}" for v in violations))
        self.raw = raw
        self.violations = violations


def problem_text(problem) -> str:
    # a reply that is not JSON at all has a message but no location
    where = ".".join(str(part) for part in problem["loc"])
    return f"{where}: {problem['msg']}" if where else problem["msg"]


def analyze(
    question: str,
    response: str,
    provider: LLMProvider,
    codebook: Codebook,
    rules: list[Rule],
    earlier: Sequence[Entry] = (),
) -> Analysis:
    """Get an analysis of one answer, asking a second time if the first reply is not usable.

    earlier is the entries retrieval picked for this answer. The reply may mention them.
    """
    system = build_system_prompt(codebook)
    user = build_user_prompt(question, response, earlier)
    # a date in the reply is allowed when the answer or one of the shown entries has it, or a
    # follow-up question, which may repeat it from the answer before
    shown = [f"{e.created_at.date().isoformat()} {e.response}" for e in earlier]
    context = "\n".join([question, response, *shown])
    known = set(codebook.active_ids())
    for attempt in (1, 2):
        # Postgres refuses a NUL, and its error would quote the words around it in the log
        raw = provider.complete_json(system, user, AnalysisOutput).text.replace("\\u0000", "")
        try:
            output = AnalysisOutput.model_validate_json(raw)
        except ValidationError as invalid:
            problems = [problem_text(problem) for problem in invalid.errors()]
        else:
            # the schema cannot list the codebook ids, so a made-up id is caught here; it is not
            # repeated, because the error is logged and the model can put the answer's words in it
            problems = [] if known.issuperset(output.themes) else ["themes: use only listed ids"]
        if problems:
            error = AnalysisParseError(raw, problems)
            logger.warning("reply %d of 2 failed validation: %s", attempt, error)
            user = f"Your last reply could not be used: {error}.\n\n{user}"
            continue

        violations = find_violations(output, rules, context=context)
        if violations:
            error = AnalysisValidationError(raw, violations)
            logger.warning("reply %d of 2 was rejected: %s", attempt, error)
            reasons = "; ".join(v.message for v in violations)
            # the note goes first so the answer stays the last thing in the prompt
            user = f"Your last reply was rejected. This time: {reasons}.\n\n{user}"
            continue

        # the page shows these as the person's own words, so one that is not in the answer goes;
        # the rest of the reply is still good
        for quote in ("change_talk", "sustain_talk"):
            if squeeze(getattr(output, quote) or "") not in squeeze(response):
                setattr(output, quote, None)
        episode = output.relational_episode
        if episode and find_wording("\n".join(episode.model_dump().values()), rules, context):
            output.relational_episode = None
        return Analysis(
            **output.model_dump(),
            prompt_version=ANALYSIS_PROMPT_VERSION,
            codebook_version=codebook.version,
        )
    raise error
