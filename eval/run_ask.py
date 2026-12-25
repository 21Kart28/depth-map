"""Score ways to answer a person's question about their own entries, on eval/questions.json.

    python eval/run_ask.py              the development people, for choosing
    python eval/run_ask.py --held-out   the held-out people instead, with what was chosen
    ... --only "everything"             one way instead of all four, for a model that costs more

Needs a real model (docs/RUNNING.md shows how to run one on this machine) and the model for lookup
by meaning (scripts/get_model.py). Four ways are compared, all with the same model:

everything               all of the person's entries in one prompt
one search, by words     the entries that share the most words with the question
one search, by meaning   the entries closest to the question
steps, by meaning        an agent that searches and reads until it can answer (ask_steps.py)

An answer is right when it names exactly the labeled entries, and none when no entry settles the
question. Whether the sentence itself is true is not scored. The people and questions are made up,
so the numbers say nothing about real entries.
"""

import argparse
import json
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from ask_steps import ask_in_steps
from real_run import CapReached, call_table, prompt_label, real_provider, real_settings, save

from depthmap.ask import ENTRIES_SHOWN, NoAnswer, ask
from depthmap.config import Settings
from depthmap.models import Entry
from depthmap.providers import (
    ProviderRefusal,
    UnusableReply,
    get_embedding_provider,
)
from depthmap.retrieval import best, vector_scores, word_scores
from depthmap.trace import TracedProvider, summarize
from depthmap.validator import load_rules

HERE = Path(__file__).parent
FIRST_DAY = datetime(2026, 1, 5, 20, tzinfo=UTC)
KINDS = ("find", "order", "count", "none")
METHODS = (
    "everything",
    "one search, by words",
    "one search, by meaning",
    "steps, by meaning",
)


def make_entries(answers: list[dict]) -> list[Entry]:
    """The person's answers as stored entries, one every three days."""
    return [
        Entry(
            id=item["id"],
            question_id="eval",
            question_text="",
            response=item["text"],
            created_at=FIRST_DAY + timedelta(days=3 * number),
            prompt_version="eval",
            codebook_version="eval",
            provider="eval",
        )
        for number, item in enumerate(answers)
    ]


def make_search(entries: list[Entry], embedder) -> Callable[[str], list[Entry]]:
    """The app's lookup over one person's entries, by meaning or, without an embedder, by words."""
    newest_first = entries[::-1]
    texts = [entry.response for entry in newest_first]
    vectors = embedder.embed(texts) if embedder else None

    def search(query: str) -> list[Entry]:
        if embedder:
            scores = vector_scores(embedder.embed([query])[0], vectors)
        else:
            scores = word_scores(query, texts)
        return [scored.entry for scored in best(newest_first, scores, ENTRIES_SHOWN, -1.0)]

    return search


def f1(named: set[str], labeled: set[str]) -> float:
    """1 when exactly the labeled entries were named, and also when both sets are empty."""
    if not named and not labeled:
        return 1.0
    return 2 * len(named & labeled) / (len(named) + len(labeled))


def interval(values: list[float]) -> str:
    draws = np.random.default_rng(0).choice(values, size=(10_000, len(values)))
    low, high = np.percentile(draws.mean(axis=1), [2.5, 97.5])
    return f"{np.mean(values):.2f} ({low:.2f} to {high:.2f})"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--held-out", action="store_true")
    parser.add_argument("--only", choices=METHODS)
    args = parser.parse_args()
    split = "held_out" if args.held_out else "dev"
    settings, rules = real_settings(), load_rules()
    provider = real_provider(settings)
    embedder = get_embedding_provider(Settings(_env_file=None, embedding_provider="local"))
    people = json.loads((HERE / "retrieval.json").read_text(encoding="utf-8"))[split]
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))[split]
    entries = {person: make_entries(answers) for person, answers in people.items()}
    by_words = {person: make_search(items, None) for person, items in entries.items()}
    by_meaning = {person: make_search(items, embedder) for person, items in entries.items()}

    def run(method: str, question: str, person: str, traced: TracedProvider) -> list[str]:
        if method == "steps, by meaning":
            search = by_meaning[person]
            return ask_in_steps(question, entries[person], search, traced, rules).entry_ids
        shown = {
            "everything": lambda question: entries[person],
            "one search, by words": by_words[person],
            "one search, by meaning": by_meaning[person],
        }[method](question)
        return ask(question, shown, traced, rules).entry_ids

    lines = [
        f"## Questions about earlier entries: {split} people, {len(questions)} questions",
        "",
        "95% intervals in brackets.",
        "",
        "| method | exactly right | F1 of the entries named | find | order | count | none |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    calls, wrong = {}, []
    for method in [args.only] if args.only else METHODS:
        calls[method], right, scores = [], defaultdict(list), []
        for item in questions:
            labeled = set(item["answers"])
            traced = TracedProvider(provider, item["id"])
            try:
                named = set(run(method, item["question"], item["person"], traced))
                got = ", ".join(sorted(named)) or "nothing"
            # any other failure, such as no server, stops the run: it says nothing about the model
            except (NoAnswer, ProviderRefusal, UnusableReply) as error:
                named, got = None, f"no answer ({error})"
            calls[method] += traced.calls
            right[item["kind"]].append(named == labeled)
            scores.append(0.0 if named is None else f1(named, labeled))
            if named != labeled:
                want = ", ".join(sorted(labeled)) or "nothing"
                wrong.append(f"- {method}, {item['id']} ({item['kind']}): {got}, not {want}")
        exact = [float(value) for values in right.values() for value in values]
        kinds = " | ".join(f"{sum(right[kind])} of {len(right[kind])}" for kind in KINDS)
        lines.append(f"| {method} | {interval(exact)} | {interval(scores)} | {kinds} |")
        print(lines[-1], flush=True)
    for method, made in calls.items():
        lines += ["", f"### {method}: the calls", "", *call_table(summarize(made))]
    lines += ["", "### Not exactly right", "", *wrong]
    text = "\n".join(lines)
    print(f"\n{text}")
    print(f"\nsaved {save(f'ask-{split}', settings.model, prompt_label('ask'), text)}")


if __name__ == "__main__":
    try:
        main()
    except CapReached as stop:
        raise SystemExit(str(stop)) from None
