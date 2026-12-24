"""Score which earlier answers each lookup method would show the model, on eval/retrieval.json.

    python eval/run_retrieval.py              the development people, for choosing
    python eval/run_retrieval.py --held-out   also the held-out people, with what was chosen

Offline. The local model is scored only when scripts/get_model.py has been run. The answers and
labels are made up, so the numbers say nothing about real entries.
Thresholds are picked on the development people and used unchanged on the held-out ones.
"""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from depthmap.config import Settings
from depthmap.providers import FakeEmbeddingProvider, get_embedding_provider
from depthmap.retrieval import vector_scores, word_scores

CASES = Path(__file__).with_name("retrieval.json")
K = 3
DRAWS = 10_000


@dataclass
class Lookup:
    """One answer looked up against the same person's earlier ones."""

    person: str
    situation: str
    relevant: set[str]
    earlier: int
    # method name -> (score, id) of every earlier answer, best first
    ranked: dict[str, list[tuple[float, str]]]


def count_scores(query: str, texts: list[str]) -> list[float]:
    """Shared words with every word counting the same, to see what weighting rare ones adds."""
    counts = [Counter(re.findall(r"[\w']+", text.lower())) for text in [query, *texts]]
    words = sorted(set().union(*counts))
    vector, *vectors = [[count[word] for word in words] for count in counts]
    return vector_scores(vector, vectors)


def hash_scores(query: str, texts: list[str]) -> list[float]:
    vector, *vectors = FakeEmbeddingProvider().embed([query, *texts])
    return vector_scores(vector, vectors)


def local_model_scores():
    """The scoring method of the local model, which keeps every vector it has made."""
    embedder = get_embedding_provider(Settings(_env_file=None, embedding_provider="local"))
    made = {}

    def scores(query: str, texts: list[str]) -> list[float]:
        for text in (query, *texts):
            if text not in made:
                (made[text],) = embedder.embed([text])
        return vector_scores(made[query], [made[text] for text in texts])

    return scores


def newest_first(query: str, texts: list[str]) -> list[float]:
    # the texts come newest first, and equal scores keep their order
    return [0.0] * len(texts)


WORDS = "shared words, rare ones count more (TF-IDF)"
MODEL = "meaning, small local model (MiniLM)"
NEWEST = f"the {K} newest"
METHODS = {
    WORDS: word_scores,
    "shared words, all counting the same": count_scores,
    "shared words, hashed into 64 counts": hash_scores,
    NEWEST: newest_first,
}


def look_up(people: dict[str, list[dict]]) -> list[Lookup]:
    lookups = []
    for person, answers in people.items():
        for number, case in enumerate(answers):
            if "relevant" not in case:
                continue
            # newest first, the order the database gives them in
            earlier = answers[:number][::-1]
            ranked = {}
            for name, method in METHODS.items():
                scores = method(case["text"], [item["text"] for item in earlier])
                pairs = [(score, item["id"]) for score, item in zip(scores, earlier, strict=True)]
                ranked[name] = sorted(pairs, key=lambda pair: -pair[0])
            # answers about one situation share its first answer, so that one names it
            situation = min(case["relevant"], default=case["id"])
            lookups.append(Lookup(person, situation, set(case["relevant"]), number, ranked))
    return lookups


def shown(lookup: Lookup, method: str, threshold: float = -1.0) -> list[str]:
    return [entry_id for score, entry_id in lookup.ranked[method][:K] if score >= threshold]


def recall(ids: list[str], relevant: set[str]) -> float:
    return len(relevant.intersection(ids)) / len(relevant)


def reciprocal_rank(ids: list[str], relevant: set[str]) -> float:
    return next((1 / place for place, name in enumerate(ids, 1) if name in relevant), 0.0)


def random_recall(earlier: int) -> float:
    """The recall K random picks get on average: each earlier answer is as likely as the next."""
    return min(K / earlier, 1.0)


def pick_threshold(lookups: list[Lookup], method: str) -> float:
    """The highest cut-off that keeps at least 90% of the recall the method has without one.

    An F1 averaged over the lookups would pick a cut-off that shows next to nothing, since
    showing nothing is right for every lookup without a relevant answer.
    """
    some = [lookup for lookup in lookups if lookup.relevant]

    def total(cut: float) -> float:
        return sum(recall(shown(lookup, method, cut), lookup.relevant) for lookup in some)

    cuts = [round(step / 100, 2) for step in range(101)]
    return max(cut for cut in cuts if total(cut) >= 0.9 * total(-1.0))


def interval(values: list[float], lookups: list[Lookup]) -> tuple[float, float]:
    """A 95% bootstrap interval for the average of values, one value per lookup.

    Whole situations are drawn again and again, not single lookups: two lookups about the same
    situation tend to go right or wrong together, so they count as less than two.
    """
    names = sorted({lookup.situation for lookup in lookups})
    sums, counts = np.zeros(len(names)), np.zeros(len(names))
    for value, lookup in zip(values, lookups, strict=True):
        sums[names.index(lookup.situation)] += value
        counts[names.index(lookup.situation)] += 1
    draws = np.random.default_rng(0).integers(len(names), size=(DRAWS, len(names)))
    averages = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    low, high = np.percentile(averages, [2.5, 97.5])
    return float(low), float(high)


def cell(values: list[float], lookups: list[Lookup]) -> str:
    low, high = interval(values, lookups)
    return f"{np.mean(values):.2f} ({low:.2f} to {high:.2f})"


def report(title: str, lookups: list[Lookup], thresholds: dict[str, float]) -> None:
    some = [lookup for lookup in lookups if lookup.relevant]
    none = [lookup for lookup in lookups if not lookup.relevant]
    situations = len({lookup.situation for lookup in some})
    chance = [random_recall(lookup.earlier) for lookup in some]
    print(f"## {title}\n")
    print(f"{len(some)} lookups with something relevant, about {situations} situations, and")
    print(f"{len(none)} with nothing relevant. 95% intervals in brackets.\n")
    print(f"| the best {K}, no threshold | recall@{K} | above random picking | MRR@{K} |")
    print("| --- | --- | --- | --- |")
    for name in METHODS:
        recalls = [recall(shown(lookup, name), lookup.relevant) for lookup in some]
        ranks = [reciprocal_rank(shown(lookup, name), lookup.relevant) for lookup in some]
        above = [mine - luck for mine, luck in zip(recalls, chance, strict=True)]
        print(f"| {name} | {cell(recalls, some)} | {cell(above, some)} | {cell(ranks, some)} |")
    print(f"| {K} at random, on average | {np.mean(chance):.2f} | | |\n")
    for name in (WORDS, MODEL):
        if name in METHODS:
            each = {
                person: np.mean(
                    [
                        recall(shown(lookup, name), lookup.relevant)
                        for lookup in some
                        if lookup.person == person
                    ]
                )
                for person in sorted({lookup.person for lookup in some})
            }
            people = ", ".join(f"{person} {value:.2f}" for person, value in each.items())
            print(f"recall@{K} for each person, {name}: {people}")
    if MODEL in METHODS:
        gains = [
            recall(shown(lookup, MODEL), lookup.relevant)
            - recall(shown(lookup, WORDS), lookup.relevant)
            for lookup in some
        ]
        print(f"recall@{K} of the local model minus shared words: {cell(gains, some)}\n")

    print(
        f"| with a threshold | recall@{K} | shown and relevant | nothing relevant, stayed quiet |"
    )
    print("| --- | --- | --- | --- |")
    for name, cut in thresholds.items():
        recalls = [recall(shown(lookup, name, cut), lookup.relevant) for lookup in some]
        places = [
            entry_id in lookup.relevant
            for lookup in lookups
            for entry_id in shown(lookup, name, cut)
        ]
        quiet = sum(not shown(lookup, name, cut) for lookup in none)
        row = f"| {name}, {cut:.2f} | {cell(recalls, some)} | {np.mean(places):.2f} "
        print(f"{row}| {quiet} of {len(none)} |")
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--held-out", action="store_true")
    args = parser.parse_args()
    if Settings(_env_file=None).embedding_folder.exists():
        METHODS[MODEL] = local_model_scores()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    dev = look_up(cases["dev"])
    thresholds = {name: pick_threshold(dev, name) for name in METHODS if name != NEWEST}
    report("Development people", dev, thresholds)
    if args.held_out:
        report("Held-out people", look_up(cases["held_out"]), thresholds)


if __name__ == "__main__":
    main()
