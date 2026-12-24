import json
import math

import httpx
import pytest

from depthmap.config import Settings
from depthmap.providers import (
    FakeEmbeddingProvider,
    HTTPEmbeddingProvider,
    LocalEmbeddingProvider,
    ProviderError,
    get_embedding_provider,
)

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


def test_local_model_without_its_files_says_how_to_get_them(tmp_path):
    settings = Settings(_env_file=None, embedding_provider="local", embedding_folder=tmp_path)
    with pytest.raises(ValueError, match="get_model.py"):
        get_embedding_provider(settings)


@pytest.fixture(scope="module")
def local_model():
    folder = Settings(_env_file=None).embedding_folder
    if not folder.exists():
        pytest.skip("no local model, see scripts/get_model.py")
    return LocalEmbeddingProvider(folder)


def test_local_model_compares_meaning_and_not_words(local_model):
    sad, unhappy, hiking = local_model.embed(["I felt so sad.", "She was unhappy.", HIKING])
    assert len(sad) == 384
    # the two share no word at all
    assert cosine(sad, unhappy) > cosine(sad, hiking)


def test_local_model_reads_the_beginning_of_a_long_text(local_model):
    start = "We went hiking. " * 100
    short, long = local_model.embed([start, start + "The lease is late. " * 200])
    assert short == long


def http_provider(handler, service="openai", **options):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return HTTPEmbeddingProvider(service, "test-key", client=client, **options)


def test_hosted_provider_sends_the_texts_and_orders_the_vectors():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        # deliberately out of order
        data = [{"index": 1, "embedding": [0.0, 1.0]}, {"index": 0, "embedding": [1.0, 0.0]}]
        return httpx.Response(200, json={"data": data})

    provider = http_provider(handler)
    assert provider.embed(["first", "second"]) == [[1.0, 0.0], [0.0, 1.0]]
    assert seen["url"] == "https://api.openai.com/v1/embeddings"
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"] == {"model": "text-embedding-3-small", "input": ["first", "second"]}
    assert provider.name == "openai:text-embedding-3-small"


def test_hosted_provider_for_the_other_service_and_another_model():
    def handler(request):
        assert str(request.url) == "https://api.voyageai.com/v1/embeddings"
        assert json.loads(request.content)["model"] == "voyage-4"
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.5]}]})

    provider = http_provider(handler, service="voyage", model="voyage-4")
    assert provider.embed(["text"]) == [[0.5]]
    assert provider.name == "voyage:voyage-4"


def test_hosted_provider_makes_no_call_for_no_texts():
    def handler(request):
        raise AssertionError("no request expected")

    assert http_provider(handler).embed([]) == []


def test_hosted_provider_error_gives_the_status_and_not_the_body():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "bad key, input was: secret text"}})

    with pytest.raises(ProviderError) as raised:
        http_provider(handler).embed(["secret text"])
    assert str(raised.value) == "embedding provider failed: HTTP 401"


@pytest.mark.parametrize(
    "payload",
    [{"data": [{"index": 0, "embedding": [1.0]}]}, {"unexpected": True}, {"data": [{"index": 0}]}],
    ids=["too few vectors", "no data", "no embedding"],
)
def test_hosted_provider_reply_of_the_wrong_shape_is_an_error(payload):
    def handler(request):
        return httpx.Response(200, json=payload)

    with pytest.raises(ProviderError):
        http_provider(handler).embed(["one", "two"])


def test_hosted_provider_that_cannot_connect_is_an_error():
    def handler(request):
        raise httpx.ConnectError("no route")

    with pytest.raises(ProviderError, match="ConnectError"):
        http_provider(handler).embed(["text"])


def test_hosted_embedding_provider_has_to_be_asked_for_by_name():
    # a key lying around in the environment must not start sending entry text anywhere
    assert get_embedding_provider(Settings(_env_file=None, OPENAI_API_KEY="k")) is None
    openai = Settings(_env_file=None, OPENAI_API_KEY="k", embedding_provider="openai")
    assert get_embedding_provider(openai).name == "openai:text-embedding-3-small"
    voyage = Settings(
        _env_file=None, VOYAGE_API_KEY="k", embedding_provider="voyage", embedding_model="voyage-4"
    )
    assert get_embedding_provider(voyage).name == "voyage:voyage-4"


def test_hosted_embedding_provider_without_its_key_is_refused():
    with pytest.raises(ValueError, match="needs its API key"):
        get_embedding_provider(Settings(_env_file=None, embedding_provider="voyage"))
