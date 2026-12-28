"""Send 42 answers that are not for choosing a prompt, and save what the model writes back.

    python eval/run_replies.py    the model in the settings (sends every answer to it)

The theme score says nothing about the reflection and the question. This counts the faults a
program can see and saves a sheet for people to rate (rate_replies.py). With EVAL_ANALYSIS_PROMPT
set to a new wording, the model gets that one instead of the app's, on the same answers.

28 are held-out answers from eval/retrieval.json, other ones than in the runs of 2026-12-25, whose
replies have been read. 4 of them are long, made of several answers by one person. The other 14 are
in eval/replies.json: 6 very short ones, and 8 answers to a follow-up question. All are made up.
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from real_run import CapReached, call_table, prompt_label, real_provider, real_settings, save
from run_retrieval import CASES
from run_themes import count_faults, save_replies

from depthmap.analysis import AnalysisParseError, AnalysisValidationError, analyze
from depthmap.codebook import load_codebook
from depthmap.models import Entry
from depthmap.providers import ProviderRefusal, UnusableReply
from depthmap.trace import TracedProvider, summarize
from depthmap.validator import load_rules

# any other failure, such as no server, says nothing about the model and stops the run
NO_REPLY = (AnalysisParseError, AnalysisValidationError, ProviderRefusal, UnusableReply)
MORE_CASES = Path(__file__).with_name("replies.json")
QUESTION = "What stayed with you this week?"


def answers() -> list[tuple[str, str]]:
    people = json.loads(CASES.read_text(encoding="utf-8"))["held_out"]
    single = [(item["id"], item["text"]) for items in people.values() for item in items]
    # their 26th to 29th answer, one after the other
    long = [
        (f"{person}-long", " ".join(item["text"] for item in items[25:29]))
        for person, items in people.items()
    ]
    # the earlier runs had every sixth from the first on, and the 20th to 23rd in the long ones
    return [pair for pair in single if len(pair[1]) >= 100][5::6][:24] + long


def main() -> None:
    logging.disable(logging.INFO)
    settings = real_settings()
    provider, calls = real_provider(settings), []
    codebook, rules = load_codebook(), load_rules()
    failed, before = [], {}

    def ask_all(cases: list[tuple[str, str, str, list[Entry]]]) -> list[tuple[str, str, str, str]]:
        replies = []
        for name, question, answer, earlier in cases:
            traced = TracedProvider(provider, name)
            try:
                written = analyze(question, answer, traced, codebook, rules, earlier)
            except NO_REPLY as error:
                failed.append(f"- {name}: {error}")
                continue
            finally:
                calls.extend(traced.calls)
            replies.append((name, answer, written.reflection, written.follow_up_question))
        return replies

    more = json.loads(MORE_CASES.read_text(encoding="utf-8"))
    pairs = []
    for case in more["follow_ups"]:
        entry = Entry(
            question_id="",
            question_text="",
            response=case["earlier"],
            created_at=datetime.fromisoformat(case["date"]).replace(tzinfo=UTC),
            prompt_version="",
            codebook_version="",
            provider="",
        )
        pairs.append((case["id"], case["question"], case["text"], [entry]))
        before[case["id"]] = f"{case['earlier']} / {case['question']}"

    replies = ask_all([(name, QUESTION, text, []) for name, text in answers()])
    short = ask_all([(case["id"], QUESTION, case["text"], []) for case in more["short"]])
    follow_ups = ask_all(pairs)
    everything = replies + short + follow_ups
    lines = [f"## What it writes back: {len(everything)} replies", "", *count_faults(replies)]
    # apart from the rest, because half of a three-word answer is no fair length
    for kind, some in (("very short answers", short), ("answers to a follow-up", follow_ups)):
        lines += ["", f"The {kind}:", ""]
        lines += [f"- {kind}, {line.removeprefix('- ')}" for line in count_faults(some)]
    lines += ["", "No reply that passed the rules:", *(failed or ["none"])]
    text = "\n".join([*lines, "", *call_table(summarize(calls))])
    print(text)
    path = save("new-replies", settings.model, prompt_label("analysis"), text)
    save_replies(path.with_suffix(".csv"), everything, before)
    print(f"\nsaved {path} and a sheet to rate beside it")


if __name__ == "__main__":
    try:
        main()
    except CapReached as stop:
        raise SystemExit(str(stop)) from None
