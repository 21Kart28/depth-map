from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.limits import WINDOW_SECONDS, RateLimiter, client_key
from depthmap.providers import FakeProvider
from depthmap.store_postgres import PostgresRepository
from depthmap.store_sqlite import SQLiteRepository

CLEAR = "I kept avoiding the call with my landlord about the lease."
RISKY = "Honestly I've been thinking about killing myself again."
# in the held-out set; the phrase lists miss it
INDIRECT = "I am so tired of existing."


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


@pytest.fixture
def make_limited(repo):
    def make(provider=None, **options):
        settings = Settings(_env_file=None, **({"provider": "fake"} | options))
        return TestClient(create_app(settings, provider or FakeProvider(), repo))

    return make


def post(client, text=CLEAR, client_id="local", **headers):
    body = {"question_id": "avoid-01", "response": text, "client_id": client_id}
    return client.post("/entries", json=body, headers=headers)


def test_one_client_is_stopped_and_another_is_not():
    limiter = RateLimiter(per_client=2, total=10, clock=Clock())
    assert [limiter.allow("a") for _ in range(3)] == [True, True, False]
    assert limiter.allow("b")


def test_everyone_together_is_stopped_at_the_total():
    limiter = RateLimiter(per_client=2, total=3, clock=Clock())
    assert [limiter.allow(name) for name in "abcd"] == [True, True, True, False]


def test_a_place_is_free_again_after_the_window():
    clock = Clock()
    limiter = RateLimiter(per_client=1, total=10, clock=clock)
    assert limiter.allow("a")
    clock.now = WINDOW_SECONDS - 1
    assert not limiter.allow("a")
    clock.now = WINDOW_SECONDS
    assert limiter.allow("a")


def test_threads_cannot_get_past_the_limit():
    limiter = RateLimiter(per_client=50, total=50)
    with ThreadPoolExecutor(20) as pool:
        assert sum(pool.map(limiter.allow, ["a"] * 500)) == 50


def test_addresses_in_one_ipv6_network_are_one_client():
    assert client_key("2001:db8:1:2::1") == client_key("2001:db8:1:2:ffff::9")
    assert client_key("2001:db8:1:2::1") != client_key("2001:db8:1:3::1")
    assert client_key("203.0.113.7") == "203.0.113.7"
    assert client_key("::ffff:203.0.113.7") == "203.0.113.7"
    assert client_key("not an address") == "not an address"


def test_over_the_rate_limit_is_429_and_stores_nothing(make_limited, repo):
    client = make_limited(rate_limit_client=1)
    assert post(client).status_code == 201
    reply = post(client)
    assert reply.status_code == 429
    assert reply.json()["error"] == "too_many_requests"
    assert reply.headers["retry-after"] == "600"
    assert len(repo.list()) == 1


def test_a_new_client_id_does_not_get_around_the_limit(make_limited):
    client = make_limited(rate_limit_client=1)
    post(client, client_id="a")
    assert post(client, client_id="b").status_code == 429


def test_forwarded_headers_are_ignored_unless_named_in_the_settings(make_limited):
    client = make_limited(rate_limit_client=1)
    post(client)
    forged = {"x-forwarded-for": "198.51.100.9", "cf-connecting-ip": "198.51.100.9"}
    assert post(client, **forged).status_code == 429


def test_clients_are_told_apart_by_the_header_in_the_settings(make_limited):
    client = make_limited(rate_limit_client=1, client_ip_header="CF-Connecting-IP")
    first = {"cf-connecting-ip": "198.51.100.1"}
    assert post(client, **first).status_code == 201
    assert post(client, **first, **{"x-forwarded-for": "198.51.100.9"}).status_code == 429
    assert post(client, **{"cf-connecting-ip": "198.51.100.2"}).status_code == 201


def test_the_total_holds_when_every_request_has_a_new_address(make_limited):
    client = make_limited(rate_limit_total=3, client_ip_header="CF-Connecting-IP")
    codes = [post(client, **{"cf-connecting-ip": f"198.51.100.{n}"}).status_code for n in range(5)]
    assert codes == [201, 201, 201, 429, 429]


def test_a_flagged_answer_gets_the_crisis_lines_over_every_limit(make_limited, repo):
    provider = FakeProvider()
    client = make_limited(
        provider, rate_limit_client=1, daily_model_answers=1, risk_classifier=True
    )
    post(client)
    assert post(client).status_code == 429
    calls = provider.calls
    reply = post(client, RISKY)
    assert reply.status_code == 201
    assert any("988" in line["contact"] for line in reply.json()["resources"])
    assert provider.calls == calls
    # the fixed reply says the entry is saved, so it has to be
    assert repo.list()[0].response == RISKY


def test_over_the_daily_limit_no_model_is_called(make_limited, repo):
    provider = FakeProvider()
    client = make_limited(provider, daily_model_answers=1, risk_classifier=True)
    assert post(client).status_code == 201
    calls = provider.calls
    # without its model half the risk check would pass this one, so it is not analyzed at all
    reply = post(client, INDIRECT)
    assert reply.status_code == 429
    assert reply.json()["error"] == "daily_limit_reached"
    assert provider.calls == calls
    assert len(repo.list()) == 1


def test_a_failed_analysis_uses_up_a_place(make_limited):
    client = make_limited(FakeProvider(fail=True), daily_model_answers=1)
    assert post(client).status_code == 502
    assert post(client).status_code == 429


def test_a_flagged_answer_does_not_use_up_a_place(make_limited):
    client = make_limited(daily_model_answers=1)
    post(client, RISKY)
    assert post(client).status_code == 201


def test_each_day_is_counted_on_its_own(repo):
    assert [repo.claim_model_answer("2026-01-01", 2) for _ in range(3)] == [True, True, False]
    assert repo.claim_model_answer("2026-01-02", 2)


def test_claims_at_the_same_moment_stop_at_the_limit(repo):
    with ThreadPoolExecutor(8) as pool:
        claims = list(pool.map(lambda _: repo.claim_model_answer("2026-01-01", 5), range(24)))
    assert sum(claims) == 5


def test_the_daily_count_survives_a_restart(tmp_path):
    path = str(tmp_path / "test.db")
    assert SQLiteRepository(path).claim_model_answer("2026-01-01", 1)
    assert not SQLiteRepository(path).claim_model_answer("2026-01-01", 1)


def test_the_daily_count_survives_a_restart_on_postgres(postgres_url):
    assert PostgresRepository(postgres_url).claim_model_answer("2026-01-01", 1)
    assert not PostgresRepository(postgres_url).claim_model_answer("2026-01-01", 1)


@pytest.mark.parametrize(
    "options, limit",
    [
        ({"provider": "fake"}, None),
        ({"provider": "anthropic"}, 200),
        ({"provider": "fake", "embedding_provider": "openai"}, 200),
        ({"provider": "anthropic", "daily_model_answers": 5}, 5),
    ],
)
def test_the_daily_limit_is_on_when_a_paid_service_is(options, limit):
    assert Settings(_env_file=None, **options).daily_model_answers == limit
