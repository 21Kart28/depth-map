from datetime import UTC, datetime

import pytest
from test_store import make_entry

from depthmap.providers import FakeEmbeddingProvider
from depthmap.retrieval import retrieve

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def candidate(vector):
    return (make_entry(created_at=NOW), vector)


def named(entry_id, vector, response="text"):
    entry = make_entry(created_at=NOW).model_copy(update={"id": entry_id, "response": response})
    return (entry, vector)


def ids(found):
    return [scored.entry.id for scored in found]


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


def test_k_of_zero_gives_nothing():
    assert retrieve([1.0, 0.0], [candidate([1.0, 0.0])], k=0) == []


def test_threshold_keeps_the_near_one_only():
    candidates = [named("near", [1.0, 0.1]), named("far", [0.1, 1.0])]
    assert ids(retrieve([1.0, 0.0], candidates, threshold=0.5)) == ["near"]
    assert retrieve([1.0, 0.0], candidates, threshold=0.999) == []


def test_opposite_vectors_are_below_the_default_threshold():
    assert retrieve([1.0, 0.0], [named("opposite", [-1.0, 0.0])]) == []


def test_all_zero_candidate_does_not_hide_a_real_one():
    candidates = [named("empty", [0.0, 0.0]), named("real", [1.0, 0.0])]
    assert ids(retrieve([1.0, 0.0], candidates, threshold=-1.0)) == ["real"]


def test_vector_of_another_size_is_skipped():
    candidates = [named("old-model", [1.0, 0.0, 0.0]), named("ok", [1.0, 0.0])]
    assert ids(retrieve([1.0, 0.0], candidates)) == ["ok"]


def test_equal_scores_keep_the_order_given():
    candidates = [named(name, [1.0, 0.0]) for name in ("newest", "middle", "oldest")]
    assert ids(retrieve([1.0, 0.0], candidates, k=2)) == ["newest", "middle"]


def test_entry_with_shared_words_is_found_through_the_offline_provider():
    provider = FakeEmbeddingProvider()
    texts = {
        "landlord": "I put off calling the landlord about the broken heater again.",
        "exam": "The chemistry exam went better than I expected.",
        "friend": "We got dinner and talked about her new job.",
    }
    candidates = [named(key, provider.embed([text])[0], text) for key, text in texts.items()]
    query = provider.embed(["I still have not called the landlord about the heater."])[0]
    assert ids(retrieve(query, candidates, k=1)) == ["landlord"]
