import math

from depthmap.providers import FakeEmbeddingProvider

LANDLORD = "I kept avoiding the call with my landlord about the lease."
LANDLORD_AGAIN = "I still have not made the call to my landlord about the lease."
HIKING = "We went hiking on Saturday and saw two deer."


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.hypot(*a) * math.hypot(*b))


def test_one_vector_per_text_in_order():
    provider = FakeEmbeddingProvider(dimension=16)
    vectors = provider.embed([LANDLORD, HIKING, LANDLORD])
    assert [len(vector) for vector in vectors] == [16, 16, 16]
    assert vectors[0] == vectors[2]
    assert vectors[0] != vectors[1]


def test_no_texts_gives_no_vectors():
    assert FakeEmbeddingProvider().embed([]) == []


def test_texts_that_share_words_are_closer():
    landlord, again, hiking = FakeEmbeddingProvider().embed([LANDLORD, LANDLORD_AGAIN, HIKING])
    assert cosine(landlord, again) > 0.5
    assert cosine(landlord, again) > cosine(landlord, hiking)


def test_case_and_punctuation_do_not_change_the_vector():
    loud, plain = FakeEmbeddingProvider().embed(
        ["The LEASE, the landlord!", "the lease the landlord"]
    )
    assert loud == plain


def test_each_word_is_counted():
    (vector,) = FakeEmbeddingProvider(dimension=8).embed(["landlord lease landlord"])
    assert sorted(vector, reverse=True)[:3] == [2.0, 1.0, 0.0]


def test_same_slot_on_every_run():
    # a fixed value: with hash() in place of hashlib this number would change between runs
    (vector,) = FakeEmbeddingProvider().embed(["landlord"])
    assert vector.index(1.0) == 58


def test_text_without_words_is_all_zeros():
    assert FakeEmbeddingProvider(dimension=4).embed(["", "  ?!  "]) == [[0.0] * 4, [0.0] * 4]


def test_words_outside_english_are_counted_whole():
    # split at the accents, "café naïve" would count as three words
    (vector,) = FakeEmbeddingProvider().embed(["café naïve"])
    assert sum(vector) == 2.0
