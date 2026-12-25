from datetime import timedelta

import pytest
from test_store import NOW, make_entry

from depthmap.providers import FakeEmbeddingProvider
from depthmap.retrieval import best, vector_scores, word_scores

HEATER = "I still have not called the landlord about the heater."
EARLIER = {
    "landlord": "I put off calling the landlord about the broken heater again.",
    "exam": "The chemistry exam went better than I expected.",
    "friend": "We got dinner and talked about her new job.",
}


def ids(scores, k=3, threshold=0.0, names=("newest", "middle", "oldest")):
    entries = [
        make_entry(created_at=NOW - timedelta(days=age)).model_copy(update={"id": name})
        for age, name in enumerate(names[: len(scores)])
    ]
    return [scored.entry.id for scored in best(entries, scores, k, threshold)]


def test_vectors_are_compared_by_direction_and_not_by_length():
    scores = vector_scores([1.0, 0.0], [[50.0, 0.0], [1.0, 1.0], [0.0, 2.0], [-1.0, 0.0]])
    assert scores == pytest.approx([1.0, 0.7071, 0.0, -1.0], abs=1e-4)


def test_all_zero_vectors_score_zero():
    # an answer with no words embeds to zeros offline; dividing by its length must not crash
    assert vector_scores([0.0, 0.0], [[1.0, 0.0]]) == [0.0]
    assert vector_scores([1.0, 0.0], [[0.0, 0.0], [1.0, 0.0]]) == [0.0, 1.0]


def test_nothing_earlier_gives_no_scores():
    assert vector_scores([1.0, 0.0], []) == []
    assert word_scores(HEATER, []) == []


def test_word_score_worked_by_hand():
    # three texts with the query; "a" is in all of them and weighs 1, "b" is in two and weighs
    # 1 + ln(4/3) = 1.2877, "c" is in one and weighs 1 + ln(4/2) = 1.6931, each times ln 2
    # query a b against a b is 1; against a c it is 1 / (1.6304 * 1.9664) = 0.3119
    assert word_scores("a b", ["A, b!", "a c"]) == pytest.approx([1.0, 0.3119], abs=1e-4)


def test_a_rare_shared_word_counts_more_than_a_common_one():
    texts = ["the lease", "the dog", "the lamp", "a heater"]
    lease, dog, *_ = word_scores("the lease", texts)
    assert lease > 2 * dog


def test_a_curly_apostrophe_is_the_same_word():
    assert word_scores("I didn't", ["I didn’t"]) == pytest.approx([1.0])


def test_texts_without_shared_words_or_any_words_score_zero():
    assert word_scores("landlord", ["dinner", "", "?!"]) == [0.0, 0.0, 0.0]
    assert word_scores("?!", ["dinner"]) == [0.0]


def test_best_come_first_and_k_limits_them():
    assert ids([0.2, 0.9, 0.5]) == ["middle", "oldest", "newest"]
    assert ids([0.2, 0.9, 0.5], k=2) == ["middle", "oldest"]
    assert ids([0.2, 0.9, 0.5], k=0) == []


def test_scores_under_the_threshold_are_left_out():
    assert ids([0.2, 0.9, 0.5], threshold=0.5) == ["middle", "oldest"]
    assert ids([0.2, 0.9, 0.5], threshold=0.95) == []


def test_equal_scores_keep_the_order_given():
    assert ids([0.5, 0.5, 0.5], k=2) == ["newest", "middle"]


def test_entry_about_the_same_thing_is_found_both_ways():
    texts = list(EARLIER.values())
    query, *vectors = FakeEmbeddingProvider().embed([HEATER, *texts])
    for scores in (word_scores(HEATER, texts), vector_scores(query, vectors)):
        assert ids(scores, k=1, names=list(EARLIER)) == ["landlord"]
