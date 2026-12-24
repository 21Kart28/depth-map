import json

import pytest
from run_retrieval import CASES, score

from depthmap.safety import load_lexicon, screen

NONE_RELEVANT = ([], set())


def test_score_averages_over_answers():
    result = score([(["a", "x", "b"], {"a", "b"}), (["x", "c"], {"c", "d"}), NONE_RELEVANT])
    assert result["recall"] == 0.75
    assert result["precision"] == pytest.approx(0.5)
    assert result["mrr"] == 0.75


def test_nothing_relevant_only_counts_as_shown_or_not():
    result = score([(["a"], {"a"}), (["x"], set()), NONE_RELEVANT])
    assert result["recall"] == result["mrr"] == 1.0
    assert result["filled"] == 0.5


def test_a_miss_scores_zero():
    assert score([(["x"], {"a"}), NONE_RELEVANT])["mrr"] == 0.0


def test_labels_point_at_earlier_answers():
    lexicon = load_lexicon()
    earlier = set()
    for case in json.loads(CASES.read_text(encoding="utf-8"))["answers"]:
        assert set(case.get("relevant", [])) <= earlier, case["id"]
        assert not screen(case["text"], lexicon).flagged, case["id"]
        earlier.add(case["id"])
