from datetime import UTC, datetime

import pytest
from test_store import make_entry

from depthmap.retrieval import retrieve

pytestmark = pytest.mark.skip(reason="retrieve() is not written yet")

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def candidate(vector):
    return (make_entry(created_at=NOW), vector)


def test_best_match_comes_first():
    same = candidate([1.0, 0.0])
    near = candidate([1.0, 1.0])
    found = retrieve([1.0, 0.0], [near, same], k=2, threshold=0.0)
    assert [scored.entry for scored in found] == [same[0], near[0]]
    assert found[0].score == pytest.approx(1.0)
    assert found[1].score == pytest.approx(0.7071, abs=1e-4)


def test_length_of_a_vector_does_not_change_its_score():
    (found,) = retrieve([1.0, 0.0], [candidate([50.0, 0.0])], threshold=0.0)
    assert found.score == pytest.approx(1.0)


def test_k_limits_the_number_returned():
    candidates = [candidate([1.0, float(i)]) for i in range(5)]
    assert len(retrieve([1.0, 0.0], candidates, k=2, threshold=0.0)) == 2


def test_candidates_under_the_threshold_are_left_out():
    unrelated = candidate([0.0, 1.0])
    assert retrieve([1.0, 0.0], [unrelated], threshold=0.3) == []


def test_excluded_entry_is_left_out():
    own = candidate([1.0, 0.0])
    assert retrieve([1.0, 0.0], [own], threshold=0.0, exclude_id=own[0].id) == []


def test_no_candidates_gives_nothing():
    assert retrieve([1.0, 0.0], []) == []


def test_all_zero_vectors_match_nothing():
    # an answer with no words embeds to zeros offline; dividing by its length must not crash
    assert retrieve([0.0, 0.0], [candidate([1.0, 0.0])], threshold=0.0) == []
    assert retrieve([1.0, 0.0], [candidate([0.0, 0.0])], threshold=0.1) == []
