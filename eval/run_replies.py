"""Send 28 answers that are not for choosing a prompt, and save what the model writes back.

    python eval/run_replies.py    the model in the settings (sends every answer to it)

The theme score says nothing about the reflection and the question. This counts the faults a
program can see and saves a sheet for people to rate (rate_replies.py). The answers are every sixth
of the held-out ones in eval/retrieval.json with 100 characters or more, and 4 long ones made of
several answers by one person. They are made up, like all the others.
"""

import json
import logging

from real_run import CapReached, call_table, prompt_label, real_provider, real_settings, save
from run_retrieval import CASES
from run_themes import count_faults, save_replies

from depthmap.analysis import AnalysisParseError, AnalysisValidationError, analyze
from depthmap.codebook import load_codebook
from depthmap.providers import ProviderRefusal, UnusableReply
from depthmap.trace import TracedProvider, summarize
from depthmap.validator import load_rules

# any other failure, such as no server, says nothing about the model and stops the run
NO_REPLY = (AnalysisParseError, AnalysisValidationError, ProviderRefusal, UnusableReply)
QUESTION = "What stayed with you this week?"


def answers() -> list[tuple[str, str]]:
    people = json.loads(CASES.read_text(encoding="utf-8"))["held_out"]
    single = [(item["id"], item["text"]) for items in people.values() for item in items]
    # their 20th to 23rd answer, one after the other
    long = [
        (f"{person}-long", " ".join(item["text"] for item in items[19:23]))
        for person, items in people.items()
    ]
    return [pair for pair in single if len(pair[1]) >= 100][::6][:24] + long


def main() -> None:
    logging.disable(logging.INFO)
    settings = real_settings()
    provider, calls = real_provider(settings), []
    codebook, rules = load_codebook(), load_rules()
    replies, failed = [], []
    for name, answer in answers():
        traced = TracedProvider(provider, name)
        try:
            written = analyze(QUESTION, answer, traced, codebook, rules)
        except NO_REPLY as error:
            failed.append(f"- {name}: {error}")
            continue
        finally:
            calls += traced.calls
        replies.append((name, answer, written.reflection, written.follow_up_question))
    lines = [f"## What it writes back: {len(replies)} replies", "", *count_faults(replies)]
    lines += ["", "No reply that passed the rules:", *(failed or ["none"])]
    text = "\n".join([*lines, "", *call_table(summarize(calls))])
    print(text)
    path = save("new-replies", settings.model, prompt_label("analysis"), text)
    save_replies(path.with_suffix(".csv"), replies)
    print(f"\nsaved {path} and a sheet to rate beside it")


if __name__ == "__main__":
    try:
        main()
    except CapReached as stop:
        raise SystemExit(str(stop)) from None
