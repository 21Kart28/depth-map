"""Score which earlier answers retrieval shows the model, on the set in eval/retrieval.json.

    python eval/run_retrieval.py

Offline, with the same embedder, limit and threshold the live copy uses. The answers and labels
are made up, so the numbers say nothing about real entries.
"""

import json
from pathlib import Path

from depthmap.models import Entry
from depthmap.providers import FakeEmbeddingProvider
from depthmap.retrieval import retrieve

CASES = Path(__file__).with_name("retrieval.json")
K = 3


def score(rows: list[tuple[list[str], set[str]]]) -> dict[str, float]:
    """Averages over (ids shown best first, ids that are relevant), one row per looked-up answer."""
    recalls, precisions, ranks, filled = [], [], [], []
    for shown, relevant in rows:
        # recall has nothing to divide by here, so these rows only count what was shown anyway
        if not relevant:
            filled.append(bool(shown))
            continue
        hits = [entry_id in relevant for entry_id in shown]
        recalls.append(sum(hits) / len(relevant))
        precisions.append(sum(hits) / K)
        ranks.append(1 / (hits.index(True) + 1) if any(hits) else 0.0)
    return {
        "recall": sum(recalls) / len(recalls),
        "precision": sum(precisions) / len(precisions),
        "mrr": sum(ranks) / len(ranks),
        "filled": sum(filled) / len(filled),
    }


def main() -> None:
    cases = json.loads(CASES.read_text(encoding="utf-8"))["answers"]
    vectors = FakeEmbeddingProvider().embed([case["text"] for case in cases])
    entries = [
        Entry(
            id=case["id"],
            question_id="eval",
            question_text="eval",
            response=case["text"],
            prompt_version="eval",
            codebook_version="eval",
            provider="eval",
        )
        for case in cases
    ]
    found, newest, best = [], [], []
    at_random = []
    pairs = over = 0
    for number, case in enumerate(cases):
        # newest first, the order the database gives them in
        earlier = list(zip(entries, vectors, strict=True))[:number][::-1]
        pairs += number
        over += len(retrieve(vectors[number], earlier, k=number))
        if "relevant" not in case:
            continue
        relevant = set(case["relevant"])
        found.append(([s.entry.id for s in retrieve(vectors[number], earlier, k=K)], relevant))
        newest.append(([entry.id for entry, _ in earlier[:K]], relevant))
        best.append((sorted(relevant)[:K], relevant))
        if relevant:
            at_random.append(K / number)

    empty = sum(not relevant for _, relevant in found)
    print(f"## Retrieval: {len(found)} answers looked up, {empty} with nothing relevant\n")
    print(f"| | recall@{K} | precision@{K} | MRR@{K} | nothing relevant, shown something |")
    print("| --- | --- | --- | --- | --- |")
    for name, rows in (
        ("shared words (the app)", found),
        (f"the {K} newest", newest),
        ("best possible", best),
    ):
        s = score(rows)
        print(
            f"| {name} | {s['recall']:.2f} | {s['precision']:.2f} | {s['mrr']:.2f} "
            f"| {s['filled'] * empty:.0f} of {empty} |"
        )
    print(f"\nRecall@{K} of {K} picked at random: {sum(at_random) / len(at_random):.2f}")
    print(f"Pairs of answers over the threshold: {over} of {pairs} ({over / pairs:.0%})")


if __name__ == "__main__":
    main()
