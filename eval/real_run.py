"""What the evals share when they run on a real model: the settings, the result file, the calls."""

import hashlib
import subprocess
from datetime import datetime
from pathlib import Path

from depthmap.config import Settings
from depthmap.models import StepStats

RESULTS = Path(__file__).with_name("results")


def real_settings() -> Settings:
    """The app's own settings, or a stop with a message when they would pick the offline program."""
    settings = Settings()
    if settings.provider == "fake":
        raise SystemExit(
            "this run needs a real model: set ANTHROPIC_API_KEY, or DEPTHMAP_PROVIDER=local"
        )
    return settings


def prompt_label(name: str, version: str, prompt: str) -> str:
    """A prompt's version and a short hash of its text, so a changed word shows as a new prompt."""
    return f"{name} {version} {hashlib.sha256(prompt.encode()).hexdigest()[:8]}"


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
    path = RESULTS / f"{name}-{model}-{now:%Y-%m-%d-%H%M}.md"
    path.write_text(f"{head}\n{text}\n", encoding="utf-8", newline="\n")
    return path
