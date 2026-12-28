"""What the evals share when they run on a real model: the settings, the result file, the calls."""

import hashlib
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from depthmap.ask import ASK_PROMPT, ASK_PROMPT_VERSION, build_ask_prompt
from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.models import Entry, StepStats
from depthmap.prompts import analysis
from depthmap.providers import (
    AnthropicProvider,
    LLMProvider,
    ProviderError,
    Reply,
    get_provider,
)
from depthmap.safety import classifier
from depthmap.trace import PRICES

RESULTS = Path(__file__).with_name("results")
# the dollars of each call, one per line. A file, because the evals are separate programs that
# share one cap
SPENT = Path(__file__).with_name("spent.txt")


class CapReached(ProviderError):
    pass


class CappedProvider:
    """Passes calls on until what they cost, by the prices in trace.py, reaches the cap."""

    def __init__(self, provider: LLMProvider, cap: float):
        # false for nan as well, which no sum ever reaches
        if not 0 < cap <= 20:
            raise SystemExit("EVAL_MAX_DOLLARS has to be more than 0 and at most 20")
        if provider.model not in PRICES:
            raise SystemExit(f"no price for {provider.model} in trace.py, so no cap can hold")
        self.name = provider.name
        self.model = provider.model
        self._provider = provider
        self._cap = cap
        self.stop: CapReached | None = None

    def complete_json(self, system: str, user: str, schema) -> Reply:
        spent = sum(map(float, SPENT.read_text().split())) if SPENT.exists() else 0.0
        if spent >= self._cap:
            # kept too, because the API answers any failed call with the same short sentence
            self.stop = CapReached(
                f"stopped at the dollar cap: ${spent:.4f} spent, cap ${self._cap:.2f}. "
                "This eval did not finish, so it saved no result file."
            )
            raise self.stop
        try:
            reply = self._provider.complete_json(system, user, schema)
        except ProviderError as error:
            self._write_down(error)
            raise
        self._write_down(reply)
        return reply

    def _write_down(self, result: Reply | ProviderError) -> None:
        price_in, price_out = PRICES[self.model]
        dollars = (result.input_tokens * price_in + result.output_tokens * price_out) / 1e6
        with SPENT.open("a") as file:
            file.write(f"{dollars:.8f}\n")


def real_provider(settings: Settings) -> LLMProvider:
    """The model in the settings, behind a dollar cap when EVAL_MAX_DOLLARS is set."""
    provider = get_provider(settings)
    if isinstance(provider, AnthropicProvider):
        # one busy moment in 350 calls would end the run or count as a wrong answer, so a refused
        # connection, a rate limit or a server error is waited out
        provider.max_retries = 5
    cap = os.environ.get("EVAL_MAX_DOLLARS")
    return CappedProvider(provider, float(cap)) if cap else provider


def new_wording(name: str) -> str:
    return os.environ.get(name, "").replace("\r\n", "\n").strip()


def real_settings() -> Settings:
    """The app's own settings, or a stop with a message when they would pick the offline program."""
    # the evals answer as guests, who get the keyword program when an invite code is set
    settings = Settings(invite_code=None)
    if settings.provider == "fake":
        raise SystemExit(
            "this run needs a real model: set ANTHROPIC_API_KEY, or DEPTHMAP_PROVIDER=local"
        )
    # a new wording of a prompt is scored here first, and goes in the app after that
    if new := new_wording("EVAL_RISK_PROMPT"):
        classifier.RISK_PROMPT = new
        classifier.RISK_PROMPT_VERSION = f"v{int(classifier.RISK_PROMPT_VERSION[1:]) + 1}"
    # the text before the list of themes, which is added to it as in the app
    if new := new_wording("EVAL_ANALYSIS_PROMPT"):
        big, small = analysis.ANALYSIS_PROMPT_VERSION.split(".")
        analysis.SYSTEM_PROMPT = new
        analysis.ANALYSIS_PROMPT_VERSION = f"{big}.{int(small) + 1}"
    return settings


def prompt_label(name: str) -> str:
    """A prompt's version and a short hash of all the text sent, with an example filled in."""
    entry = Entry(
        id="example",
        question_id="example",
        question_text="",
        response="An earlier answer.",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        prompt_version="",
        codebook_version="",
        provider="",
    )
    version, system, user = {
        "analysis": (
            analysis.ANALYSIS_PROMPT_VERSION,
            analysis.build_system_prompt(load_codebook()),
            analysis.build_user_prompt("A question?", "An answer.", [entry]),
        ),
        "risk check": (
            classifier.RISK_PROMPT_VERSION,
            classifier.RISK_PROMPT,
            classifier.build_risk_prompt("An answer."),
        ),
        "ask": (ASK_PROMPT_VERSION, ASK_PROMPT, build_ask_prompt("A question?", [entry])),
    }[name]
    return f"{name} {version} {hashlib.sha256((system + user).encode()).hexdigest()[:8]}"


def call_table(stats: list[StepStats]) -> list[str]:
    lines = [
        "| step | calls | failed | answers with 2+ calls | median s | 95% in s | tokens in | out |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for s in stats:
        lines.append(
            f"| {s.step} | {s.calls} | {s.failed} | {s.asked_again} | {s.median_seconds:.1f} "
            f"| {s.p95_seconds:.1f} | {s.input_tokens} | {s.output_tokens} |"
        )
    return lines


def save(name: str, model: str, prompts: str, text: str) -> Path:
    """Write one run to eval/results/ with the date, commit, model and prompt versions on top."""
    # --dirty marks a run on uncommitted code, which nobody could repeat from the commit alone
    commit = subprocess.run(
        ["git", "describe", "--always", "--dirty"],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    now = datetime.now()
    head = f"- date: {now:%Y-%m-%d %H:%M}\n- commit: {commit}\n"
    head += f"- model: {model}\n- prompts: {prompts}\n"
    RESULTS.mkdir(exist_ok=True)
    # a name like qwen3:4b or org/model is no file name
    model = re.sub(r"[^\w.-]", "-", model)
    path = RESULTS / f"{name}-{model}-{now:%Y-%m-%d-%H%M}.md"
    path.write_text(f"{head}\n{text}\n", encoding="utf-8", newline="\n")
    return path
