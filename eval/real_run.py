"""What the evals share when they run on the real model: the settings check and the result file."""

import subprocess
from datetime import datetime
from pathlib import Path

from depthmap.config import Settings

RESULTS = Path(__file__).with_name("results")


def real_settings() -> Settings:
    """The app's own settings, or a stop with a message when they would pick the offline program."""
    settings = Settings()
    if settings.provider == "fake":
        raise SystemExit("this run needs the real model: set ANTHROPIC_API_KEY first")
    return settings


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
