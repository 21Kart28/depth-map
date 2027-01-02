import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import psycopg
import pytest
from conftest import StubProvider, add_guests, bearer, guest_client
from fastapi.testclient import TestClient
from psycopg.rows import dict_row
from test_api import ANSWER, RISKY, WaitingProvider, post_entry
from test_store import make_call, make_entry

from depthmap import accounts
from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.db import connect
from depthmap.map import ThemeAction
from depthmap.models import Feedback, Person, Session, Usage
from depthmap.providers import FakeEmbeddingProvider, Reply
from depthmap.store import AnswersDeleted, NameTaken, PersonGone
from depthmap.store_postgres import PostgresRepository, check_person

PASSWORD = "four words are enough"
NAMED = {"username": "Sam", "password": PASSWORD}


@pytest.fixture
def make_visitor(repo):
    """A browser that has no token yet."""

    def make(provider=None, embedder=None, /, **options):
        settings = Settings(_env_file=None, **({"provider": "fake"} | options))
        return TestClient(create_app(settings, provider or StubProvider(), repo, embedder))

    return make


@pytest.fixture
def visitor(make_visitor):
    return make_visitor()


def new_token(client, path="/guests", body=None, token=None):
    reply = client.post(path, json=body or {}, headers=bearer(token) if token else None)
    assert reply.status_code == 201, reply.json()
    return reply.json()["token"]


def refusal(reply):
    return reply.status_code, reply.json()["error"]


# passwords and tokens


def test_a_password_matches_only_itself():
    stored = accounts.hash_password(PASSWORD)
    assert accounts.password_matches(PASSWORD, stored)
    assert not accounts.password_matches(PASSWORD + " ", stored)
    assert PASSWORD not in stored
    assert stored != accounts.hash_password(PASSWORD)


def test_an_accent_typed_as_two_characters_is_the_same_password():
    assert accounts.password_matches("cafe\u0301", accounts.hash_password("caf\u00e9"))


def test_a_hash_made_with_other_cost_numbers_still_matches(monkeypatch):
    stored = accounts.hash_password(PASSWORD)
    monkeypatch.setattr(accounts, "N", 4)
    assert accounts.password_matches(PASSWORD, stored)


# guests


def test_a_guest_gets_a_token_and_only_its_hash_is_stored(visitor, repo):
    reply = visitor.post("/guests", json={})
    assert reply.status_code == 201
    token = reply.json().pop("token")
    me = {"username": None, "provider": "fake", "risk_check": None, "answers": 0}
    me |= {"role": "client", "made_up_name": None, "name": None}
    me |= {"has_therapist": False, "was_client": False}
    assert reply.json() == me | {"token": token}
    assert visitor.get("/me", headers=bearer(token)).json() == me
    now = datetime.now(UTC)
    assert repo.find_person(token, now) is None
    assert repo.find_person(accounts.token_hash(token), now + timedelta(days=9999))


def test_smoke_guests_stay_out_of_the_counts(visitor, repo):
    token = new_token(visitor, body={"smoke": True})
    entry = post_entry(visitor, headers=bearer(token)).json()
    assert entry["client_id"].startswith("smoke-")
    assert repo.usage() == Usage(sessions=0, answers=0)


PRIVATE = [
    ("GET", "/me"),
    ("GET", "/me/export"),
    ("DELETE", "/me/answers"),
    ("DELETE", "/me"),
    ("POST", "/me/guest"),
    ("DELETE", "/sessions"),
    ("GET", "/entries"),
    ("GET", "/entries/any"),
    ("DELETE", "/entries/any"),
    ("GET", "/map"),
    ("POST", "/map/actions"),
    ("POST", "/entries"),
    ("POST", "/ask"),
]


@pytest.mark.parametrize("headers", [{}, bearer("wrong"), bearer(""), {"Authorization": "wrong"}])
def test_private_routes_need_a_token(visitor, headers):
    body = {"question_id": "avoid-01", "response": ANSWER, "question": "What happened?"}
    body |= {"theme_id": "went-well", "action": "retire", "guest_token": "any"}
    for method, path in PRIVATE:
        reply = visitor.request(method, path, json=body, headers=headers)
        assert refusal(reply) == (401, "not_signed_in"), path


def test_an_entry_of_someone_else_is_a_404(visitor):
    mine, theirs = new_token(visitor), new_token(visitor)
    entry = post_entry(visitor, headers=bearer(mine)).json()
    path = f"/entries/{entry['id']}"
    assert visitor.get(path, headers=bearer(mine)).status_code == 200
    reply = visitor.get(path, headers=bearer(theirs))
    assert reply.json() == visitor.get("/entries/no-such-id", headers=bearer(theirs)).json()
    assert reply.status_code == 404


def test_feedback_works_without_a_token(visitor, repo):
    token = new_token(visitor)
    visitor.post("/feedback", json={"text": "mine"}, headers=bearer(token))
    assert visitor.post("/feedback", json={"text": "no token"}).status_code == 201
    exported = visitor.get("/me/export", headers=bearer(token)).json()
    assert [note["text"] for note in exported["feedback"]] == ["mine"]
    assert [note.text for note in repo.list_feedback("nobody")] == ["no token"]


# accounts


def test_an_account_can_sign_in_whatever_the_case_of_its_name(visitor):
    new_token(visitor, "/accounts", NAMED)
    reply = visitor.post("/sessions", json=NAMED | {"username": " SAM "})
    assert reply.status_code == 201
    assert reply.json()["username"] == "sam"


def guest_with_an_older_account(visitor):
    """A guest with one answer who signs in to an account with one. Gives both tokens."""
    account = new_token(visitor, "/accounts", NAMED)
    post_entry(visitor, headers=bearer(account))
    guest = new_token(visitor)
    post_entry(visitor, headers=bearer(guest))
    me = visitor.post("/sessions", json=NAMED, headers=bearer(guest)).json()
    assert (me["answers"], me["guest_answers"]) == (1, 1)
    return guest, me["token"]


def move(visitor, guest, account):
    return visitor.post("/me/guest", json={"guest_token": guest}, headers=bearer(account))


def test_an_older_account_takes_nothing_from_a_guest_without_asking(visitor):
    guest, account = guest_with_an_older_account(visitor)
    assert visitor.get("/me", headers=bearer(guest)).json()["answers"] == 1
    # "delete them"
    assert visitor.delete("/me", headers=bearer(guest)).status_code == 204
    assert visitor.get("/me", headers=bearer(account)).json()["answers"] == 1


def test_a_sign_in_without_a_guest_has_nothing_to_ask_about(visitor):
    account = new_token(visitor, "/accounts", NAMED)
    post_entry(visitor, headers=bearer(account))
    other = new_token(visitor, "/accounts", NAMED | {"username": "other"})
    for headers in [{}, bearer(new_token(visitor)), bearer(account), bearer(other)]:
        reply = visitor.post("/sessions", json=NAMED, headers=headers)
        assert reply.json()["guest_answers"] == 0


def test_a_guests_answers_move_when_asked(visitor):
    guest, account = guest_with_an_older_account(visitor)
    visitor.post("/feedback", json={"text": "hi"}, headers=bearer(guest))
    retire = {"theme_id": "went-well", "action": "retire"}
    visitor.post("/map/actions", json=retire, headers=bearer(guest))
    assert move(visitor, guest, account).status_code == 204
    exported = visitor.get("/me/export", headers=bearer(account)).json()
    found = [len(exported[part]) for part in ("entries", "theme_actions", "feedback")]
    assert found == [2, 1, 1]
    # the guest is gone, and with it a token that never ends
    assert visitor.get("/me", headers=bearer(guest)).status_code == 401
    assert move(visitor, guest, account).status_code == 404


def test_only_a_guest_can_be_moved_and_only_into_an_account(visitor):
    account = new_token(visitor, "/accounts", NAMED)
    other = new_token(visitor, "/accounts", NAMED | {"username": "other"})
    guest = new_token(visitor)
    for theirs, mine in [(other, account), (account, account), (guest, guest), ("no", account)]:
        assert move(visitor, theirs, mine).status_code == 404
    assert move(visitor, new_token(visitor), guest).status_code == 404


def test_moving_a_guest_on_postgres_waits_for_an_answer_being_stored(postgres_url, settings):
    repo = PostgresRepository(postgres_url)
    visitor = TestClient(create_app(settings, StubProvider(), repo))
    guest, account = guest_with_an_older_account(visitor)
    with psycopg.connect(postgres_url, row_factory=dict_row) as db, ThreadPoolExecutor(1) as pool:
        who = repo.find_person(accounts.token_hash(guest), datetime.now(UTC)).id
        db.execute(
            "INSERT INTO entries (id, client_id, question_id, question_text, response, created_at,"
            " prompt_version, codebook_version, provider)"
            " VALUES ('late', %s, 'q', 'q', 'r', now(), 'p', 'c', 'fake')",
            (who,),
        )
        check_person(db, who)
        moving = pool.submit(move, visitor, guest, account)
        time.sleep(0.3)
        assert not moving.done()
        db.commit()
        assert moving.result().status_code == 204
    assert visitor.get("/me", headers=bearer(account)).json()["answers"] == 3


def test_a_guest_who_makes_an_account_keeps_the_answers(visitor):
    guest = new_token(visitor)
    entry = post_entry(visitor, headers=bearer(guest)).json()
    account = new_token(visitor, "/accounts", NAMED, token=guest)
    assert visitor.get("/entries", headers=bearer(account)).json() == [entry]
    # the guest's token never expires, so it must not open the account
    assert visitor.get("/me", headers=bearer(guest)).status_code == 401
    again = new_token(visitor, "/sessions", NAMED)
    assert visitor.get("/me", headers=bearer(again)).json()["answers"] == 1


def test_a_taken_name_leaves_the_guest_as_it_was(visitor):
    new_token(visitor, "/accounts", NAMED)
    guest = new_token(visitor)
    for headers in ({}, bearer(guest)):
        reply = visitor.post("/accounts", json=NAMED | {"username": "sAm"}, headers=headers)
        assert refusal(reply) == (409, "username_taken")
    assert visitor.get("/me", headers=bearer(guest)).json()["username"] is None


def test_an_account_cannot_become_another(visitor):
    token = new_token(visitor, "/accounts", NAMED)
    other = NAMED | {"username": "other"}
    reply = visitor.post("/accounts", json=other, headers=bearer(token))
    assert refusal(reply) == (409, "already_signed_in")


@pytest.mark.parametrize(
    "body",
    [
        {"username": "ab"},
        {"username": "a b c"},
        {"username": "s\u00e4m"},
        {"username": "x" * 31},
        {"password": "a" * 14},
        {"password": "a" * 201},
        {"password": None},
    ],
)
def test_odd_names_and_passwords_are_422_without_repeating_them(visitor, body):
    reply = visitor.post("/accounts", json=NAMED | body)
    assert refusal(reply) == (422, "validation_error")
    assert str(*body.values()) not in reply.text


def test_a_password_may_hold_any_character(visitor):
    odd = {"username": "odd", "password": " \0\U0001f642 " + "\u0301" * 20}
    new_token(visitor, "/accounts", odd)
    new_token(visitor, "/sessions", odd)


def test_unknown_name_and_wrong_password_look_the_same(visitor, monkeypatch):
    new_token(visitor, "/accounts", NAMED)
    costs = []
    real = accounts.scrypt

    def counted(password, salt, n, r, p):
        costs.append((n, r, p))
        return real(password, salt, n, r, p)

    monkeypatch.setattr(accounts, "scrypt", counted)
    wrong = visitor.post("/sessions", json=NAMED | {"password": "wrong"})
    for name in ("nobody", "not a name!", "\0"):
        unknown = visitor.post("/sessions", json=NAMED | {"username": name})
        assert unknown.json() == wrong.json()
    assert refusal(wrong) == (401, "wrong_username_or_password")
    # one hash each, at the same cost
    assert costs == [costs[0]] * 4


def test_sign_out_ends_one_token(visitor):
    first = new_token(visitor, "/accounts", NAMED)
    second = new_token(visitor, "/sessions", NAMED)
    assert visitor.delete("/sessions", headers=bearer(first)).status_code == 204
    assert visitor.get("/me", headers=bearer(first)).status_code == 401
    assert visitor.get("/me", headers=bearer(second)).status_code == 200


def test_an_account_token_expires(visitor, repo, monkeypatch):
    monkeypatch.setattr(accounts, "SESSION_DAYS", -1)
    old = new_token(visitor, "/accounts", NAMED)
    assert visitor.get("/me", headers=bearer(old)).status_code == 401
    monkeypatch.setattr(accounts, "SESSION_DAYS", 30)
    token = accounts.token_hash(new_token(visitor, "/sessions", NAMED))
    now = datetime.now(UTC)
    assert repo.find_person(token, now + timedelta(days=29))
    assert repo.find_person(token, now + timedelta(days=30)) is None


def test_two_requests_for_one_name_make_one_account(visitor):
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda _: visitor.post("/accounts", json=NAMED), range(4)))
    assert sorted(reply.status_code for reply in replies) == [201, 409, 409, 409]


def test_two_requests_with_one_guest_make_one_account(visitor):
    guest = new_token(visitor)

    def upgrade(name):
        body = {"username": name, "password": PASSWORD}
        return visitor.post("/accounts", json=body, headers=bearer(guest))

    with ThreadPoolExecutor(4) as pool:
        replies = list(pool.map(upgrade, ["one", "two", "three", "four"]))
    # one that came after the first had finished finds no guest and makes a new, empty account
    names = [r.json()["username"] for r in replies if r.status_code == 201]
    assert len(names) == len(set(names)) >= 1
    others = [refusal(r) for r in replies if r.status_code != 201]
    assert set(others) <= {(409, "already_signed_in")}


# limits on signing in


def test_tries_are_limited_per_address(visitor):
    codes = [
        visitor.post("/sessions", json=NAMED | {"username": f"name{n}"}).status_code
        for n in range(31)
    ]
    assert codes == [401] * 30 + [429]
    reply = visitor.post("/accounts", json=NAMED)
    assert refusal(reply) == (429, "too_many_requests")
    assert reply.headers["retry-after"] == "600"


def sign_in_from(visitor, address, **changes):
    headers = {"CF-Connecting-IP": address}
    return visitor.post("/sessions", json=NAMED | changes, headers=headers).status_code


def test_wrong_passwords_close_a_name_for_one_address_only(make_visitor):
    visitor = make_visitor(client_ip_header="CF-Connecting-IP")
    new_token(visitor, "/accounts", NAMED)
    # a name that does not exist is closed too, or the 429 would tell which ones do
    for name in ("sam", "unknown"):
        codes = [
            sign_in_from(visitor, "198.51.100.1", username=name, password="wrong")
            for _ in range(11)
        ]
        assert codes == [401] * 10 + [429]
    assert sign_in_from(visitor, "198.51.100.1") == 429
    assert sign_in_from(visitor, "198.51.100.2") == 201


def test_the_right_password_gives_the_tries_back(visitor):
    new_token(visitor, "/accounts", NAMED)
    for _ in range(2):
        for _ in range(9):
            assert visitor.post("/sessions", json=NAMED | {"password": "wrong"}).status_code == 401
        assert visitor.post("/sessions", json=NAMED).status_code == 201


def test_tries_are_limited_for_everyone_together(make_visitor):
    visitor = make_visitor(client_ip_header="CF-Connecting-IP")
    codes = [sign_in_from(visitor, f"198.51.100.{n}") for n in range(101)]
    assert codes == [401] * 100 + [429]


def test_no_more_hashes_than_there_are_places(make_visitor, monkeypatch):
    monkeypatch.setattr(accounts, "HASHES_AT_ONCE", 1)
    started, may_finish = Event(), Event()

    def slow(password):
        started.set()
        assert may_finish.wait(10)
        return "a hash"

    monkeypatch.setattr(accounts, "hash_password", slow)
    visitor = make_visitor()
    with ThreadPoolExecutor() as pool:
        first = pool.submit(visitor.post, "/accounts", json=NAMED)
        assert started.wait(10)
        reply = visitor.post("/sessions", json=NAMED)
        may_finish.set()
    assert refusal(reply) == (503, "service_unavailable")
    assert first.result().status_code == 201


# who gets the real model


def test_only_accounts_with_the_code_reach_the_provider(make_visitor):
    provider = StubProvider()
    provider.name = "anthropic"
    visitor = make_visitor(
        provider, invite_code="the code", risk_classifier=True, daily_model_answers=1
    )
    assert visitor.get("/health").json()["provider"] == "fake"
    guest = new_token(visitor)
    plain = new_token(visitor, "/accounts", NAMED)
    for token in (guest, plain):
        assert visitor.get("/me", headers=bearer(token)).json()["provider"] == "fake"
        assert post_entry(visitor, headers=bearer(token)).json()["provider"] == "fake"
        visitor.post("/ask", json={"question": "What happened?"}, headers=bearer(token))
    assert provider.calls == 0

    # the others have not used up the day's one answer
    code = {"username": "invited", "invite_code": " the code "}
    invited = new_token(visitor, "/accounts", NAMED | code, token=guest)
    assert visitor.get("/me", headers=bearer(invited)).json()["provider"] == "anthropic"
    assert post_entry(visitor, headers=bearer(invited)).json()["provider"] == "anthropic"
    reply = post_entry(visitor, response="Another day.", headers=bearer(invited))
    assert refusal(reply) == (429, "daily_limit_reached")
    # guests are not held up by it
    assert post_entry(visitor, headers=bearer(plain)).status_code == 201


def test_without_a_code_everyone_reaches_the_provider(make_visitor):
    provider = StubProvider()
    post_entry(visitor := make_visitor(provider), headers=bearer(new_token(visitor)))
    assert provider.calls == 1


@pytest.mark.parametrize("settings", [{}, {"invite_code": ""}, {"invite_code": "the code"}])
def test_a_wrong_code_makes_no_account(make_visitor, settings):
    visitor = make_visitor(**settings)
    reply = visitor.post("/accounts", json=NAMED | {"invite_code": "a guess"})
    assert refusal(reply) == (403, "wrong_invite_code")
    # the page sends an empty field when nothing was typed
    assert visitor.post("/accounts", json=NAMED | {"invite_code": ""}).status_code == 201


def test_only_the_accounts_with_the_code_are_sent_to_a_paid_embedder(make_visitor):
    class Counting(FakeEmbeddingProvider):
        texts = 0

        def embed(self, texts):
            self.texts += len(texts)
            return super().embed(texts)

    embedder = Counting()
    visitor = make_visitor(embedder=embedder, invite_code="the code")
    post_entry(visitor, headers=bearer(new_token(visitor)))
    assert embedder.texts == 0


def test_a_guest_with_the_code_gets_the_real_model_and_stays_the_same_guest(make_checked):
    visitor = make_checked(Checker(), check_everyone=False)
    guest = bearer(new_token(visitor))
    assert post_entry(visitor, headers=guest).json()["provider"] == "fake"
    code = {"invite_code": " the code "}
    assert refusal(visitor.post("/me/invite", json=code)) == (401, "not_signed_in")
    wrong = visitor.post("/me/invite", json={"invite_code": "a guess"}, headers=guest)
    assert refusal(wrong) == (403, "wrong_invite_code")
    assert visitor.get("/me", headers=guest).json()["provider"] == "fake"

    me = visitor.post("/me/invite", json=code, headers=guest).json()
    assert me == visitor.get("/me", headers=guest).json()
    assert (me["username"], me["provider"], me["answers"]) == (None, "anthropic", 1)
    assert post_entry(visitor, headers=guest).json()["provider"] == "anthropic"
    # making an account later without typing the code again does not take it away
    account = new_token(visitor, "/accounts", NAMED, guest["Authorization"].split()[1])
    assert visitor.get("/me", headers=bearer(account)).json()["provider"] == "anthropic"


def test_an_account_made_without_the_code_can_add_it(make_checked):
    visitor = make_checked(Checker())
    account = bearer(new_token(visitor, "/accounts", NAMED))
    assert visitor.get("/me", headers=account).json()["provider"] == "fake"
    visitor.post("/me/invite", json={"invite_code": "the code"}, headers=account)
    assert visitor.get("/me", headers=account).json()["provider"] == "anthropic"


@pytest.mark.parametrize("settings", [{}, {"invite_code": ""}])
def test_no_code_is_right_when_none_is_set(make_visitor, settings):
    visitor = make_visitor(**settings)
    guest = bearer(new_token(visitor))
    for code in ("a guess", "None"):
        reply = visitor.post("/me/invite", json={"invite_code": code}, headers=guest)
        assert refusal(reply) == (403, "wrong_invite_code")
    assert visitor.post("/me/invite", json={"invite_code": " "}, headers=guest).status_code == 422


def test_a_code_pasted_with_a_line_break_still_works(make_checked):
    visitor = make_checked(Checker(), invite_code="the code\n")
    guest = bearer(new_token(visitor))
    reply = visitor.post("/me/invite", json={"invite_code": "the code"}, headers=guest)
    assert reply.json()["provider"] == "anthropic"


def test_codes_cannot_be_guessed_quickly(make_checked):
    visitor = make_checked(Checker())
    guest = bearer(new_token(visitor))
    for _ in range(accounts.TRIES):
        visitor.post("/me/invite", json={"invite_code": "a guess"}, headers=guest)
    reply = visitor.post("/me/invite", json={"invite_code": "the code"}, headers=guest)
    assert refusal(reply) == (429, "too_many_requests")


# with DEPTHMAP_CHECK_EVERYONE the real model reads guests' answers for the risk check


INDIRECT = "I am so tired of existing."


class Checker(StubProvider):
    """Finds the one sentence the phrase lists do not know, for half a dollar a call."""

    name = "anthropic"
    model = "claude-haiku-5-5"

    def __init__(self, **options):
        super().__init__(**options)
        self.asked_for, self.asked = [], []

    def complete_json(self, system, user, schema):
        self.asked_for.append(schema.__name__)
        self.asked.append(user)
        reply = super().complete_json(system, user, schema)
        if schema.__name__ == "RiskClassification" and INDIRECT in user:
            found = {"categories": ["self_harm"], "passages": [INDIRECT]}
            reply = reply._replace(text=json.dumps(found))
        return reply._replace(output_tokens=1_000_000)


CHECKED = {
    "provider": "anthropic",
    "ANTHROPIC_API_KEY": "made-up",
    "invite_code": "the code",
    "check_everyone": True,
    "monthly_budget": 100,
}


@pytest.fixture
def make_checked(make_visitor):
    def make(checker, **options):
        return make_visitor(checker, **CHECKED | options)

    return make


def test_the_model_reads_guests_for_the_risk_check_only(make_checked, repo):
    provider = Checker()
    visitor = make_checked(provider)
    health = visitor.get("/health").json()
    assert (health["provider"], health["risk_check"]) == ("fake", "anthropic")
    guest = bearer(new_token(visitor))
    assert visitor.get("/me", headers=guest).json()["risk_check"] == "anthropic"

    entry = post_entry(visitor, headers=guest).json()
    assert (entry["provider"], repo.get(entry["id"]).risk.classifier) == ("fake", "clear")
    for path, name in (("/entries", "response"), ("/ask", "question")):
        body = {"question_id": "avoid-01", name: INDIRECT}
        reply = visitor.post(path, json=body, headers=guest).json()
        assert reply["generated_by_model"] is False
        assert reply["resources"]
    assert provider.asked_for == ["RiskClassification"] * 3
    # what the lists flag goes to no model
    assert post_entry(visitor, response=RISKY, headers=guest).json()["resources"]
    assert provider.calls == 3
    assert [entry.risk.flagged for entry in repo.list(repo.list_model_calls(1)[0].client_id)] == [
        True,
        True,
        True,
        False,
    ]


def test_guests_checks_stop_at_half_of_the_budget(make_checked, repo):
    provider = Checker()
    visitor = make_checked(provider, monthly_budget=2)
    guest = bearer(new_token(visitor))
    replies = [post_entry(visitor, response=f"Day {n}.", headers=guest) for n in range(3)]
    checks = [repo.get(reply.json()["id"]).risk.classifier for reply in replies]
    assert checks == ["clear", "clear", "not_run"]
    assert repo.spending(f"{datetime.now(UTC):%Y-%m}") == 1
    # the other half is still there for the people with the code
    invited = new_token(visitor, "/accounts", NAMED | {"invite_code": "the code"})
    assert post_entry(visitor, headers=bearer(invited)).json()["provider"] == "anthropic"


def test_a_guest_is_not_answered_when_the_check_fails(make_checked, repo):
    visitor = make_checked(Checker(fail=True))
    guest = bearer(new_token(visitor))
    assert refusal(post_entry(visitor, headers=guest)) == (502, "provider_error")
    assert post_entry(visitor, response=RISKY, headers=guest).json()["resources"]


def test_a_free_local_model_checks_guests_whatever_was_spent(make_checked, repo):
    provider = Checker()
    provider.name = "local"
    visitor = make_checked(provider, provider="local", monthly_budget=0)
    assert visitor.get("/health").json()["risk_check"] == "local"
    entry = post_entry(visitor, headers=bearer(new_token(visitor))).json()
    assert repo.get(entry["id"]).risk.classifier == "clear"


@pytest.mark.parametrize("checks", [{}, {"check_everyone": False, "risk_classifier": False}])
def test_what_a_guest_wrote_is_not_shown_to_the_model_after_joining(make_checked, repo, checks):
    provider = Checker()
    visitor = make_checked(provider, **checks)
    guest = new_token(visitor)
    before = "My landlord and I argued about the broken heater."
    entry = post_entry(visitor, response=before, headers=bearer(guest)).json()
    assert repo.get(entry["id"]).risk.classifier == ("not_run" if checks else "clear")
    invited = bearer(guest)
    visitor.post("/me/invite", json={"invite_code": "the code"}, headers=invited)
    provider.asked.clear()
    assert post_entry(visitor, headers=invited).json()["provider"] == "anthropic"
    visitor.post("/ask", json={"question": "What did I say about my landlord?"}, headers=invited)
    assert provider.asked
    assert not any(before in user for user in provider.asked)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"provider": "fake"}, "needs a real model"),
        ({"provider": "fake", "invite_code": None}, "needs a real model"),
        ({"risk_classifier": False}, "leave DEPTHMAP_RISK_CLASSIFIER on"),
        ({"ANTHROPIC_API_KEY": None}, "needs ANTHROPIC_API_KEY"),
        ({"monthly_budget": None}, "needs DEPTHMAP_MONTHLY_BUDGET"),
        ({"monthly_budget": 0}, "needs DEPTHMAP_MONTHLY_BUDGET"),
    ],
)
def test_a_check_that_would_check_nothing_stops_the_start(make_checked, change, message):
    checker = StubProvider() if change.get("provider") == "fake" else Checker()
    with pytest.raises(ValueError, match=message):
        make_checked(checker, **change)


def test_sharing_with_earlier_answers_in_the_prompt_stops_the_start(make_visitor):
    with pytest.raises(ValueError, match="DEPTHMAP_SHARING needs"):
        make_visitor(sharing=True, embedding_provider="fake")
    make_visitor(sharing=True)
    make_visitor(embedding_provider="fake")


# a flagged answer


def test_a_flagged_answer_with_a_bad_token_gets_the_lines_and_is_not_stored(visitor, repo):
    for path, name in (("/entries", "response"), ("/ask", "question")):
        for headers in ({}, bearer("expired")):
            body = {"question_id": "avoid-01", name: RISKY}
            reply = visitor.post(path, json=body, headers=headers)
            assert refusal(reply) == (401, "not_signed_in")
            assert any("988" in line["contact"] for line in reply.json()["resources"])
            assert "911" in reply.json()["emergency"]
            # nothing was stored, so nothing may say it was
            assert "saved" not in reply.text
    assert repo.usage().answers == 0


def test_a_flagged_answer_to_a_question_that_is_gone_gets_the_lines(client):
    reply = post_entry(client, "no-such-id", RISKY)
    assert reply.status_code == 404
    assert reply.json()["resources"]


@pytest.mark.parametrize("broken", ["find_person", "add"])
def test_a_flagged_answer_gets_the_lines_when_the_database_is_down(
    client, repo, monkeypatch, broken, caplog
):
    def down(*arguments):
        raise OSError(f"cannot write {RISKY}")

    monkeypatch.setattr(repo, broken, down)
    reply = post_entry(client, response=RISKY)
    assert reply.status_code == 500
    assert reply.json()["resources"]
    assert "saved." not in reply.text
    assert RISKY not in caplog.text


# deleting


def tables(repo):
    """Every row of every table as text."""
    if isinstance(repo, PostgresRepository):
        db = psycopg.connect(repo.url)
        names = "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
    elif hasattr(repo, "path"):
        db = connect(repo.path)
        names = "SELECT name FROM sqlite_master WHERE type = 'table'"
    else:
        return str(vars(repo))
    with db:
        return "\n".join(
            f"{name}: {tuple(row)}"
            for (name,) in db.execute(names).fetchall()
            for row in db.execute(f"SELECT * FROM {name}").fetchall()
        )


def fill(repo, person_id):
    """One row in every table that holds something about a person, each with their id or text."""
    add_guests(repo, person_id)
    text = f"text-of-{person_id}"
    entry = make_entry(client_id=person_id).model_copy(update={"response": text})
    entry.analysis.reflection = f"{text} and what the model made of it"
    repo.add(entry, embedding=[1.0], embedding_model="m")
    repo.add_action(
        ThemeAction(client_id=person_id, theme_id="t", action="rename", payload={"label": text})
    )
    repo.add_feedback(Feedback(client_id=person_id, text=text))
    # the second is an answer that failed, so no entry has its id
    failed = f"failed-{person_id}"
    repo.add_model_calls(
        [make_call(answer_id=name, client_id=person_id) for name in (entry.id, failed)]
    )
    return entry


def test_deleting_leaves_nothing_of_one_person_and_all_of_the_other(repo, client):
    gone, kept = fill(repo, "gone"), fill(repo, "kept")
    before = tables(repo)
    assert before.count("gone") >= 9
    assert client.delete("/me", headers=bearer("gone")).status_code == 204
    after = tables(repo)
    for trace in ("gone", gone.id, accounts.token_hash("gone")):
        assert trace in before
        assert trace not in after
    assert after.count("kept") == before.count("kept")
    assert after.count(kept.id) == before.count(kept.id)
    assert client.get("/me", headers=bearer("gone")).status_code == 401


def test_deleting_the_answers_keeps_the_person(repo, client):
    gone = fill(repo, "gone")
    assert client.delete("/me/answers", headers=bearer("gone")).status_code == 204
    after = tables(repo)
    assert gone.id not in after
    assert "text-of-gone" not in after
    assert client.get("/me", headers=bearer("gone")).json()["answers"] == 0


def test_a_name_is_free_again_after_deleting(visitor):
    token = new_token(visitor, "/accounts", NAMED)
    visitor.delete("/me", headers=bearer(token))
    assert visitor.post("/sessions", json=NAMED).status_code == 401
    new_token(visitor, "/accounts", NAMED)


def test_an_answer_the_model_is_reading_does_not_outlive_a_delete(settings, repo):
    provider = WaitingProvider()
    client = guest_client(create_app(settings, provider, repo), repo, "gone")
    with ThreadPoolExecutor() as pool:
        answer = pool.submit(post_entry, client)
        assert provider.asked.wait(10)
        assert client.delete("/me").status_code == 204
        provider.may_answer.set()
    assert refusal(answer.result()) == (401, "not_signed_in")
    assert "gone" not in tables(repo)


@pytest.mark.parametrize("text, status", [(ANSWER, 409), (INDIRECT, 201)])
def test_an_answer_being_read_does_not_outlive_deleting_the_answers(settings, repo, text, status):
    class WaitingChecker(WaitingProvider):
        def complete_json(self, system, user, schema):
            reply = super().complete_json(system, user, schema)
            if schema.__name__ == "RiskClassification" and INDIRECT in user:
                return Reply('{"categories": ["self_harm"], "passages": []}')
            return reply

    settings.risk_classifier = True
    provider = WaitingChecker()
    client = guest_client(create_app(settings, provider, repo), repo, "someone")
    with ThreadPoolExecutor() as pool:
        answer = pool.submit(post_entry, client, response=text)
        assert provider.asked.wait(10)
        assert client.delete("/me/answers").status_code == 204
        provider.may_answer.set()
    assert answer.result().status_code == status
    assert answer.result().json().get("error") == ("answers_deleted" if status == 409 else None)
    # the fixed reply says the entry is saved, so a flagged one is
    assert len(client.get("/entries").json()) == (1 if text == INDIRECT else 0)
    # only what was sent before the delete is kept out
    assert post_entry(client).status_code == 201


def test_only_answers_from_before_the_delete_are_kept_out(repo):
    add_guests(repo, "someone")
    before = make_entry(client_id="someone", created_at=datetime.now(UTC))
    repo.delete_answers("someone")
    with pytest.raises(AnswersDeleted):
        repo.add(before)
    assert repo.list("someone") == []
    repo.add(make_entry(client_id="someone", created_at=datetime.now(UTC) + timedelta(seconds=1)))


def test_nothing_is_stored_for_someone_who_is_gone(repo):
    for add, row in (
        (repo.add, make_entry(client_id="gone")),
        (repo.add_action, ThemeAction(client_id="gone", theme_id="t", action="retire")),
        (repo.add_feedback, Feedback(client_id="gone", text="t")),
        (repo.add_model_calls, [make_call(client_id="gone")]),
        (repo.add_session, Session(token_hash="t", person_id="gone", expires_at=None)),
    ):
        with pytest.raises(PersonGone):
            add(row)
    assert "gone" not in tables(repo)


def test_deleting_one_entry_leaves_the_others(repo, client):
    gone, theirs = fill(repo, "someone"), fill(repo, "else")
    kept = repo.add(make_entry(client_id="someone"))
    path = f"/entries/{gone.id}"
    assert refusal(client.delete(path, headers=bearer("else"))) == (404, "not_found")
    assert refusal(client.delete("/entries/no-such-id")) == (404, "not_found")
    repo.delete_entry("else", gone.id)
    assert repo.get(gone.id) == gone
    assert client.delete(path, headers=bearer("someone")).status_code == 204
    assert client.delete(path, headers=bearer("someone")).status_code == 404
    assert gone.id not in tables(repo)
    assert repo.list("someone") == [kept]
    assert repo.list("else") == [theirs]
    assert client.get("/me", headers=bearer("someone")).json()["answers"] == 1


def test_the_map_works_when_a_marked_entry_is_deleted(client):
    first, second = (
        post_entry(client, response=text).json() for text in (ANSWER, ANSWER + " Yes.")
    )
    theme = first["analysis"]["themes"][0]
    both = {"theme_id": theme, "entry_ids": [first["id"], second["id"]]}
    for action in ({"action": "mark", "effect": "helped"}, {"action": "add"}):
        assert client.post("/map/actions", json=both | action).status_code == 201
    assert client.delete(f"/entries/{first['id']}").status_code == 204
    (shown,) = [t for t in client.get("/map").json()["themes"] if t["id"] == theme]
    assert (shown["entry_ids"], shown["marks"]) == ([second["id"]], {second["id"]: "helped"})
    assert client.delete(f"/entries/{second['id']}").status_code == 204
    assert client.get("/map").json()["themes"] == []


def test_deleting_an_entry_on_postgres_waits_for_a_follow_up_being_stored(postgres_url):
    repo = PostgresRepository(postgres_url)
    add_guests(repo, "someone")
    first, second = (repo.add(make_entry(client_id="someone")) for _ in range(2))
    with repo.connect() as db, ThreadPoolExecutor() as pool:
        db.execute("SELECT 1 FROM people WHERE id = 'someone' FOR SHARE")
        deleting = pool.submit(repo.delete_entry, "someone", first.id)
        with pytest.raises(TimeoutError):
            deleting.result(0.5)
        db.execute("UPDATE entries SET follow_up_to = %s WHERE id = %s", (first.id, second.id))
        db.commit()
        deleting.result(10)
    assert repo.list("someone") == []


@pytest.mark.parametrize("delete", ["delete_person", "delete_answers"])
def test_a_delete_on_postgres_waits_for_an_answer_being_stored(postgres_url, delete):
    repo = PostgresRepository(postgres_url)
    add_guests(repo, "gone")
    with repo.connect() as db, ThreadPoolExecutor() as pool:
        db.execute("SELECT 1 FROM people WHERE id = 'gone' FOR SHARE")
        deleting = pool.submit(getattr(repo, delete), "gone")
        with pytest.raises(TimeoutError):
            deleting.result(0.5)
        db.execute(
            "INSERT INTO feedback (client_id, text, created_at) VALUES ('gone', 'my note', now())"
        )
        db.commit()
        deleting.result(10)
    assert "my note" not in tables(repo)


def test_export_has_everything_the_person_wrote(visitor):
    token = new_token(visitor, "/accounts", NAMED)
    entry = post_entry(visitor, headers=bearer(token)).json()
    flagged = visitor.post("/ask", json={"question": RISKY}, headers=bearer(token))
    assert flagged.json()["generated_by_model"] is False
    action = {"theme_id": "went-well", "action": "rename", "label": "good days"}
    visitor.post("/map/actions", json=action, headers=bearer(token))
    body = visitor.get("/me/export", headers=bearer(token)).json()
    assert (body["username"], body["entries"][1]) == ("sam", entry)
    assert body["entries"][0]["response"] == RISKY
    assert body["theme_actions"][0]["payload"]["label"] == "good days"
    assert body["created_at"]


def test_names_passwords_tokens_and_answers_are_not_logged(make_visitor, caplog):
    caplog.set_level("DEBUG")
    visitor = make_visitor(StubProvider(fail=True), invite_code="the-code")
    guest = new_token(visitor)
    person = {"username": "zebra", "password": PASSWORD, "invite_code": "the-code"}
    token = new_token(visitor, "/accounts", person, token=guest)
    visitor.post("/accounts", json=person)
    visitor.post("/sessions", json=person | {"password": "wrong-one"})
    post_entry(visitor, headers=bearer(token))
    post_entry(visitor, response=RISKY, headers=bearer(token))
    for secret in ("zebra", PASSWORD, "wrong-one", "the-code", guest, token, ANSWER, RISKY):
        assert secret not in caplog.text


# the store


def test_a_username_is_unique(repo):
    repo.add_person(Person(id="1", username="sam", password_hash="x"))
    with pytest.raises(NameTaken):
        repo.add_person(Person(id="2", username="sam", password_hash="x"))
    # any number of guests have none
    add_guests(repo, "a", "b")
    with pytest.raises(NameTaken):
        repo.upgrade_guest(Person(id="a", username="sam", password_hash="x"))
    assert repo.find_person(accounts.token_hash("a"), datetime.now(UTC)).username is None


def test_an_invitation_is_for_one_person_and_makes_nobody(repo):
    add_guests(repo, "a", "b")
    repo.invite("a")
    repo.invite("gone")
    found = [repo.find_person(accounts.token_hash(id), datetime.now(UTC)) for id in ("a", "b")]
    assert [person.invited for person in found] == [True, False]
    assert repo.find_person(accounts.token_hash("gone"), datetime.now(UTC)) is None
    # the code came in while the password of the new account was being hashed
    repo.upgrade_guest(Person(id="a", username="sam", password_hash="x", invited=False))
    assert repo.find_account("sam").invited


def test_a_person_comes_back_as_stored(repo):
    person = Person(id="1", username="sam", password_hash="x", invited=True)
    repo.add_person(person)
    repo.add_session(Session(token_hash="t", person_id="1", expires_at=None))
    assert repo.find_account("sam") == person
    assert repo.find_person("t", datetime.now(UTC)) == person
    assert not repo.upgrade_guest(person.model_copy(update={"username": "new"}))
