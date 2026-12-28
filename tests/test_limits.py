from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from conftest import StubProvider, add_guests, bearer, guest_client

from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.limits import DAY_SECONDS, WINDOW_SECONDS, RateLimiter, client_key
from depthmap.shared import warn_about_missing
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
        return guest_client(create_app(settings, provider or StubProvider(), repo), repo)

    return make


def post(client, text=CLEAR, **headers):
    body = {"question_id": "avoid-01", "response": text}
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


def test_a_window_can_be_a_day():
    clock = Clock()
    limiter = RateLimiter(per_client=1, total=10, window=DAY_SECONDS, clock=clock)
    assert limiter.allow("a")
    clock.now = DAY_SECONDS - 1
    assert not limiter.allow("a")
    clock.now = DAY_SECONDS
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
    reply = post(client, "Another day.")
    assert reply.status_code == 429
    assert reply.json()["error"] == "too_many_requests"
    assert reply.headers["retry-after"] == "600"
    assert len(repo.list()) == 1


def test_a_new_guest_does_not_get_around_the_limit(make_limited, repo):
    client = make_limited(rate_limit_client=1)
    add_guests(repo, "new")
    post(client)
    assert post(client, **bearer("new")).status_code == 429


def test_forwarded_headers_are_ignored_unless_named_in_the_settings(make_limited):
    client = make_limited(rate_limit_client=1)
    post(client)
    forged = {"x-forwarded-for": "198.51.100.9", "cf-connecting-ip": "198.51.100.9"}
    assert post(client, "Another day.", **forged).status_code == 429


def test_clients_are_told_apart_by_the_header_in_the_settings(make_limited):
    client = make_limited(rate_limit_client=1, client_ip_header="CF-Connecting-IP")
    first = {"cf-connecting-ip": "198.51.100.1"}
    assert post(client, **first).status_code == 201
    forwarded = {"x-forwarded-for": "198.51.100.9"}
    assert post(client, "Another day.", **first, **forwarded).status_code == 429
    second = {"cf-connecting-ip": "198.51.100.2"}
    assert post(client, "Another day.", **second).status_code == 201


def test_the_total_holds_when_every_request_has_a_new_address(make_limited):
    client = make_limited(rate_limit_total=3, client_ip_header="CF-Connecting-IP")
    codes = []
    for n in range(5):
        address = {"cf-connecting-ip": f"198.51.100.{n}"}
        codes.append(post(client, f"Day {n}.", **address).status_code)
    assert codes == [201, 201, 201, 429, 429]


def test_a_flagged_answer_over_the_rate_limit_is_refused_with_the_crisis_lines(make_limited, repo):
    client = make_limited(rate_limit_client=1)
    post(client)
    reply = post(client, RISKY)
    assert reply.status_code == 429
    assert "911" in reply.json()["emergency"]
    assert any("988" in line["contact"] for line in reply.json()["resources"])
    assert len(repo.list()) == 1


def test_map_changes_and_feedback_have_a_limit_of_their_own(make_limited):
    client = make_limited(rate_limit_client=1)
    change = {"theme_id": "went-well", "action": "retire"}
    codes = [client.post("/map/actions", json=change).status_code for _ in range(9)]
    codes += [client.post("/feedback", json={"text": "Hello."}).status_code for _ in range(2)]
    assert codes == [201] * 10 + [429]
    assert post(client).status_code == 201


def test_a_map_takes_no_more_than_its_number_of_changes(make_limited, monkeypatch):
    monkeypatch.setattr("depthmap.routes.map.MAX_ACTIONS", 1)
    client = make_limited()
    change = {"theme_id": "went-well", "action": "retire"}
    codes = [client.post("/map/actions", json=change).status_code for _ in range(2)]
    assert codes == [201, 409]


def test_a_request_without_the_address_header_is_logged_once(make_limited, caplog):
    warn_about_missing.cache_clear()
    client = make_limited(client_ip_header="CF-Connecting-IP")
    for _ in range(2):
        post(client)
    assert caplog.text.count("came without CF-Connecting-IP") == 1


def test_a_flagged_answer_gets_the_fixed_reply_over_the_daily_limit(make_limited, repo):
    provider = StubProvider()
    client = make_limited(provider, daily_model_answers=1, risk_classifier=True)
    post(client)
    calls = provider.calls
    reply = post(client, RISKY)
    assert reply.status_code == 201
    assert any("988" in line["contact"] for line in reply.json()["resources"])
    assert provider.calls == calls
    # the fixed reply says the entry is saved, so it has to be
    assert repo.list()[0].response == RISKY


def test_over_the_daily_limit_no_model_is_called(make_limited, repo):
    provider = StubProvider()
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
    client = make_limited(StubProvider(fail=True), daily_model_answers=1)
    assert post(client).status_code == 502
    assert post(client).status_code == 429


def test_one_address_cannot_use_up_the_day(make_limited, repo):
    options = {"daily_model_answers": 5, "rate_limit_client_day": 1}
    client = make_limited(client_ip_header="CF-Connecting-IP", **options)
    first, second = ({"cf-connecting-ip": f"198.51.100.{n}"} for n in (1, 2))
    # a flagged answer is not counted
    assert post(client, RISKY, **first).status_code == 201
    assert post(client, **first).status_code == 201
    reply = post(client, "Another day.", **first)
    assert (reply.status_code, reply.json()["error"]) == (429, "daily_limit_reached")
    assert "this address" in reply.json()["detail"]
    assert post(client, RISKY, **first).json()["generated_by_model"] is False
    assert post(client, "Another day.", **second).status_code == 201


def test_without_the_address_header_the_site_is_not_one_visitor(make_limited):
    options = {"daily_model_answers": 5, "rate_limit_client_day": 1}
    client = make_limited(client_ip_header="CF-Connecting-IP", **options)
    assert [post(client, text).status_code for text in ("One day.", "Another day.")] == [201, 201]


def test_an_answer_sent_again_is_not_counted(make_limited):
    client = make_limited(rate_limit_client=1)
    first = post(client)
    assert post(client).json() == first.json()
    assert post(client, "Another day.").status_code == 429


def test_without_a_model_an_address_has_no_limit_for_the_day(make_limited):
    client = make_limited(rate_limit_client_day=1)
    assert [post(client, text).status_code for text in ("One day.", "Another day.")] == [201, 201]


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
        ({"provider": "anthropic", "daily_model_answers": 5}, 5),
    ],
)
def test_the_daily_limit_is_on_when_a_paid_service_is(options, limit):
    assert Settings(_env_file=None, **options).daily_model_answers == limit


class PaidProvider(StubProvider):
    """Replies like the keyword program, at a million tokens written per call: half a dollar."""

    name = "anthropic"
    model = "claude-haiku-5-5"

    def complete_json(self, system, user, schema):
        return super().complete_json(system, user, schema)._replace(output_tokens=1_000_000)


def test_the_budget_stops_the_model_and_not_the_crisis_lines(make_limited, repo):
    provider = PaidProvider()
    client = make_limited(provider, monthly_budget=0.75)
    # it is checked before an answer, so the one that crosses the line is still finished
    assert [post(client, text).status_code for text in (CLEAR, "I slept.")] == [201, 201]
    calls = provider.calls
    reply = post(client, INDIRECT)
    assert (reply.status_code, reply.json()["error"]) == (429, "budget_reached")
    assert client.post("/ask", json={"question": CLEAR}).json()["error"] == "budget_reached"
    assert "resources" in post(client, RISKY).json()
    assert provider.calls == calls
    assert repo.spending(f"{datetime.now(UTC):%Y-%m}") == pytest.approx(1.0)


def test_deleting_does_not_give_the_money_back(make_limited, repo):
    client = make_limited(PaidProvider(), monthly_budget=0.5)
    assert post(client).status_code == 201
    assert client.delete("/me").status_code == 204
    add_guests(repo, "new")
    assert post(client, **bearer("new")).json()["error"] == "budget_reached"


def test_the_money_is_counted_when_the_person_is_gone(make_limited, repo):
    class Leaving(PaidProvider):
        def complete_json(self, system, user, schema):
            repo.delete_person("new")
            return super().complete_json(system, user, schema)

    add_guests(repo, "new")
    client = make_limited(Leaving(), monthly_budget=5)
    assert post(client, **bearer("new")).status_code == 401
    assert repo.spending(f"{datetime.now(UTC):%Y-%m}") == pytest.approx(0.5)
    assert repo.list_model_calls(limit=10) == []


def test_each_month_is_added_up_on_its_own(repo):
    repo.add_spending("2026-01", 0.25)
    repo.add_spending("2026-01", 0.5)
    assert (repo.spending("2026-01"), repo.spending("2026-02")) == (0.75, 0)


def test_spending_at_the_same_moment_all_counts(repo):
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: repo.add_spending("2026-01", 0.5), range(24)))
    assert repo.spending("2026-01") == 12


def test_a_budget_of_zero_lets_nothing_through(make_limited):
    assert post(make_limited(monthly_budget=0)).json()["error"] == "budget_reached"


def test_a_budget_that_cannot_be_kept_stops_the_start(repo):
    unknown = Settings(_env_file=None, provider="anthropic", model="new", monthly_budget=5)
    with pytest.raises(ValueError, match="needs the price of new"):
        create_app(unknown, repo=repo)
    # no budget, no price needed
    create_app(unknown.model_copy(update={"monthly_budget": None}), repo=repo)
