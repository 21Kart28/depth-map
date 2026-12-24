import json

import pytest
from run_retrieval import (
    CASES,
    Lookup,
    count_scores,
    interval,
    pick_threshold,
    random_recall,
    recall,
    reciprocal_rank,
    shown,
)

from depthmap.safety import load_lexicon, screen

DATA = json.loads(CASES.read_text(encoding="utf-8"))


def lookup(ranked, relevant=(), situation="s"):
    return Lookup("p", situation, set(relevant), len(ranked), {"m": ranked})


def test_recall_and_reciprocal_rank():
    assert recall(["a", "x", "b"], {"a", "b", "c", "d"}) == 0.5
    assert reciprocal_rank(["x", "a", "b"], {"a", "b"}) == 0.5
    assert reciprocal_rank(["x"], {"a"}) == 0.0


def test_counts_without_weights():
    # (1, 1) against (1, 1) and against (2, 0): 2 / (sqrt 2 * 2) = 0.707
    assert count_scores("a b", ["b a", "a a"]) == pytest.approx([1.0, 0.7071], abs=1e-4)


def test_random_recall():
    assert random_recall(12) == 0.25
    assert random_recall(2) == 1.0


def test_only_the_best_three_over_the_threshold_are_shown():
    item = lookup([(0.9, "a"), (0.5, "b"), (0.4, "c"), (0.4, "d")])
    assert shown(item, "m") == ["a", "b", "c"]
    assert shown(item, "m", 0.5) == ["a", "b"]


def test_threshold_is_the_highest_that_keeps_the_recall():
    hits = [lookup([(0.4, "a"), (0.3, "x")], "a"), lookup([(0.6, "a")], "a")]
    nothing = lookup([(0.9, "x")])
    assert pick_threshold([*hits, nothing], "m") == 0.4


def test_interval_draws_whole_situations():
    # one situation has a single value to draw, however many lookups it holds
    same = [lookup([], situation="s") for _ in range(4)]
    assert interval([1.0, 0.0, 1.0, 0.0], same) == (0.5, 0.5)
    apart = [lookup([], situation=name) for name in "abcd"]
    assert interval([1.0, 0.0, 1.0, 0.0], apart) == (0.0, 1.0)


@pytest.mark.parametrize("split", ["dev", "held_out"])
def test_labels_point_at_earlier_answers(split):
    lexicon = load_lexicon()
    for person in DATA[split].values():
        earlier = {}
        for case in person:
            relevant = case.get("relevant", [])
            assert set(relevant) <= set(earlier), case["id"]
            # everything an answer points at has to point at the same answers before it
            assert all(set(earlier[name]) <= set(relevant) for name in relevant), case["id"]
            assert not screen(case["text"], lexicon).flagged, case["id"]
            earlier[case["id"]] = relevant


def test_no_answer_is_in_both_splits():
    dev, held_out = (
        {case["text"] for person in DATA[split].values() for case in person}
        for split in ("dev", "held_out")
    )
    assert not dev & held_out
