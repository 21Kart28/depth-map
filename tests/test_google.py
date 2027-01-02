import base64
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from urllib.parse import parse_qsl

import httpx
import pytest
from conftest import StubProvider, bearer
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_accounts import NAMED, PASSWORD, move, new_token, refusal
from test_api import post_entry

from depthmap.accounts import token_hash
from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.google import TOKEN_URL, Google, challenge
from depthmap.migrate import migration_files
from depthmap.store_accounts import AccountStore

CLIENT = "123.apps.googleusercontent.com"
PAGE = "http://localhost:5173"
SETTINGS = {
    "google_client_id": CLIENT,
    "google_client_secret": "client-secret-1",
    "google_id_key": "k" * 44,
}
VERIFIER = "v" * 43
SAM = "117395327982835488254"


class FakeGoogle(httpx.BaseTransport):
    """Google's token address. It keeps Google's side of the rules, and change breaks a token."""

    def __init__(self):
        self.codes, self.change, self.reply, self.asked = {}, {}, None, 0

    def allow(self, sub=SAM, verifier=VERIFIER, page=PAGE):
        """Someone agreed on Google's page. Gives the code that it sends back."""
        code = f"code-{len(self.codes)}"
        self.codes[code] = (sub, challenge(verifier), page + "/")
        return {"code": code, "verifier": verifier}

    def handle_request(self, request):
        self.asked += 1
        assert str(request.url) == TOKEN_URL
        if callable(self.reply):
            return self.reply()
        if self.reply:
            return self.reply
        form = dict(parse_qsl(request.content.decode()))
        assert (form["client_id"], form["client_secret"]) == (CLIENT, "client-secret-1")
        # each code works once
        sub, asked_with, page = self.codes.pop(form["code"], (None, None, None))
        if (asked_with, page) != (challenge(form["code_verifier"]), form["redirect_uri"]):
            return httpx.Response(400, json={"error": "invalid_grant"})
        claims = {"iss": "https://accounts.google.com", "aud": CLIENT, "sub": sub}
        claims |= {"exp": int(time.time()) + 3600, "nonce": asked_with} | self.change
        body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
        return httpx.Response(200, json={"id_token": f"e30.{body}.sig", "access_token": "secret-a"})


@pytest.fixture
def google():
    return FakeGoogle()


@pytest.fixture
def make_page(repo, google):
    """The page and the API behind it. Each call is a new start of the app on the same database."""

    def make(**changes):
        s = Settings(_env_file=None, provider="fake", **SETTINGS | changes)
        client = Google(s.google_client_id, s.google_client_secret, s.google_id_key, s.page, google)
        app = create_app(s, StubProvider(), repo, google=client)
        return TestClient(app, headers={"Origin": s.page})

    return make


@pytest.fixture
def page(make_page):
    return make_page()


def enter(page, body, token=None):
    return page.post("/sessions/google", json=body, headers=bearer(token) if token else None)


def answers(page, token):
    return page.get("/me", headers=bearer(token)).json()["answers"]


def make_account(page, **changes):
    return new_token(page, "/accounts", NAMED | changes)


def add(page, google, token, sub=SAM, password=PASSWORD):
    body = google.allow(sub) | {"password": password}
    return page.post("/me/google", json=body, headers=bearer(token))


# off


@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
@pytest.mark.parametrize("path", ["/sessions/google", "/me/google"])
def test_without_the_settings_there_is_no_such_route(client, method, path):
    assert refusal(client.request(method, path, json={})) == (404, "not_found")


@pytest.mark.parametrize("missing", SETTINGS)
def test_half_of_the_settings_stop_the_start_except_the_key_alone(missing):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{k: v for k, v in SETTINGS.items() if k != missing})


def test_the_key_alone_leaves_it_off():
    assert not Settings(_env_file=None, google_id_key="k" * 44).google_client_id


@pytest.mark.parametrize(
    "change",
    [
        {"google_id_key": " " * 44},
        {"google_id_key": "k" * 31},
        # Google sends a code to this address
        {"cors_origins": "*"},
        {"cors_origins": "http://depth.example"},
        {"cors_origins": "https://depth.example/"},
        {"cors_origins": ""},
    ],
)
def test_wrong_settings_stop_the_start_and_keep_the_secrets_to_themselves(change):
    with pytest.raises(ValidationError) as failure:
        Settings(_env_file=None, **SETTINGS | change)
    assert "client-secret-1" not in str(failure.value)
    assert "kkk" not in str(failure.value)


def test_a_pasted_line_break_does_no_harm(make_page, google):
    first = enter(make_page(), google.allow()).json()
    pasted = {name: f" {value}\n" for name, value in SETTINGS.items()}
    assert enter(make_page(**pasted), google.allow()).json()["username"] == first["username"]


# who signs in, and what happens to what they wrote


def test_a_new_person_gets_an_account_and_finds_it_again(page, google, repo):
    first = enter(page, google.allow()).json()
    assert first["username"].startswith("google-")
    assert first["guest_answers"] == 0
    post_entry(page, headers=bearer(first["token"]))
    second = enter(page, google.allow()).json()
    assert (second["username"], second["answers"]) == (first["username"], 1)
    # its token ends after 30 days, as with a password
    later = datetime.now(UTC) + timedelta(days=31)
    assert repo.find_person(token_hash(second["token"]), later) is None


def test_someone_else_gets_another_account(page, google):
    one, two = enter(page, google.allow()).json(), enter(page, google.allow("2")).json()
    assert one["username"] != two["username"]


def test_a_guest_keeps_the_answers(page, google):
    guest = new_token(page)
    post_entry(page, headers=bearer(guest))
    me = enter(page, google.allow(), guest).json()
    assert (me["answers"], me["guest_answers"]) == (1, 0)
    # the guest's token never ends, so it must not open the account
    assert page.get("/me", headers=bearer(guest)).status_code == 401


def guest_with_an_older_account(page, google):
    account = enter(page, google.allow()).json()["token"]
    post_entry(page, headers=bearer(account))
    guest = new_token(page)
    post_entry(page, headers=bearer(guest))
    me = enter(page, google.allow(), guest).json()
    assert (me["answers"], me["guest_answers"]) == (1, 1)
    return guest, me["token"]


def test_an_older_account_takes_a_guests_answers_only_when_asked(page, google):
    guest, account = guest_with_an_older_account(page, google)
    assert answers(page, guest) == 1
    assert move(page, guest, account).status_code == 204
    assert answers(page, account) == 2


def test_an_account_does_not_get_google_by_signing_in(page, google):
    account = make_account(page)
    assert refusal(enter(page, google.allow(), account)) == (409, "already_signed_in")
    assert page.get("/me/google", headers=bearer(account)).json()["google"] is False


def test_an_account_can_add_google_and_take_it_off(page, google):
    account = make_account(page)
    post_entry(page, headers=bearer(account))
    assert add(page, google, account).status_code == 204
    assert add(page, google, account).status_code == 204
    assert page.get("/me/google", headers=bearer(account)).json() == {
        "google": True,
        "password": True,
    }
    other = enter(page, google.allow()).json()
    assert (other["username"], other["answers"]) == ("sam", 1)
    assert page.delete("/me/google", headers=bearer(account)).status_code == 204
    # what Google opened is closed, this browser stays signed in
    assert page.get("/me", headers=bearer(other["token"])).status_code == 401
    assert answers(page, account) == 1
    assert enter(page, google.allow()).json()["answers"] == 0


def test_taking_off_what_is_not_there_signs_nobody_out(page):
    account = make_account(page)
    other = new_token(page, "/sessions", NAMED)
    assert page.delete("/me/google", headers=bearer(account)).status_code == 204
    assert answers(page, other) == 0


def test_the_export_says_that_google_is_on_but_not_the_number(page, google):
    account = make_account(page)
    assert page.get("/me/export", headers=bearer(account)).json()["google_sign_in"] is False
    add(page, google, account)
    export = page.get("/me/export", headers=bearer(account))
    assert export.json()["google_sign_in"] is True
    assert SAM not in export.text


def test_adding_needs_the_password_and_a_typing_mistake_does_not_use_up_the_code(page, google):
    account = make_account(page)
    body = google.allow()
    for password, expected in [("wrong", 403), (PASSWORD, 204)]:
        reply = page.post("/me/google", json=body | {"password": password}, headers=bearer(account))
        assert reply.status_code == expected


def test_a_password_cannot_be_guessed_by_adding_google(page, google):
    account = make_account(page)
    replies = [add(page, google, account, password=f"wrong {n}").status_code for n in range(11)]
    assert replies == [403] * 10 + [429]
    assert google.asked == 0


def test_the_routes_of_an_account_need_its_token(page, google):
    for method in ("GET", "POST", "DELETE"):
        body = google.allow() | {"password": PASSWORD}
        for headers in ({}, bearer("wrong")):
            reply = page.request(method, "/me/google", json=body, headers=headers)
            assert refusal(reply) == (401, "not_signed_in")


def test_a_guest_cannot_add_google(page, google):
    assert refusal(add(page, google, new_token(page), password="")) == (403, "wrong_password")


def test_one_google_account_opens_one_account(page, google):
    enter(page, google.allow())
    account = make_account(page)
    assert refusal(add(page, google, account)) == (409, "google_account_in_use")
    assert add(page, google, account, "2").status_code == 204
    assert refusal(add(page, google, account, "3")) == (409, "google_account_in_use")


def test_the_only_way_in_cannot_be_taken_off(page, google):
    account = enter(page, google.allow()).json()["token"]
    assert refusal(page.delete("/me/google", headers=bearer(account))) == (409, "only_way_in")


@pytest.mark.parametrize("password", ["", PASSWORD, "None", "\0"])
def test_no_password_opens_an_account_without_one(page, google, password):
    made = enter(page, google.allow()).json()
    reply = page.post("/sessions", json={"username": made["username"], "password": password})
    assert refusal(reply) == (401, "wrong_username_or_password")
    assert refusal(add(page, google, made["token"], "2", password)) == (403, "wrong_password")


def test_a_made_up_person_does_not_become_an_account(page, google):
    made = page.post("/demo").json()
    for person in [made["therapist"], *made["clients"]]:
        reply = enter(page, google.allow(), person["token"])
        assert refusal(reply) == (403, "made_up")
        me = page.get("/me", headers=bearer(person["token"])).json()
        assert (me["username"], me["made_up_name"]) == (None, person["name"])


def test_an_equal_name_is_not_taken_over(page, google, monkeypatch):
    # the name made up for a new person is one that someone has already
    account = make_account(page, username="google-abc")
    monkeypatch.setattr("depthmap.google.secrets.token_hex", lambda size: "abc")
    guest = new_token(page)
    for token in (None, guest):
        assert refusal(enter(page, google.allow(), token)) == (503, "service_unavailable")
    assert page.get("/me/google", headers=bearer(account)).json()["google"] is False
    assert page.get("/me", headers=bearer(guest)).json()["username"] is None


def test_deleting_the_account_forgets_the_google_account(page, google, repo):
    account = enter(page, google.allow()).json()["token"]
    post_entry(page, headers=bearer(account))
    assert page.delete("/me", headers=bearer(account)).status_code == 204
    with AccountStore(repo)._open() as run:
        assert run("SELECT COUNT(*) AS n FROM google_accounts").fetchone()["n"] == 0
    assert enter(page, google.allow()).json()["answers"] == 0


@pytest.mark.parametrize("is_guest", [False, True])
def test_two_tabs_at_once_make_one_account(page, google, is_guest):
    guest = new_token(page) if is_guest else None
    bodies = [google.allow() for _ in range(4)]
    with ThreadPoolExecutor(4) as pool:
        replies = list(pool.map(lambda body: enter(page, body, guest), bodies))
    assert {reply.status_code for reply in replies} == {201}
    assert len({reply.json()["username"] for reply in replies}) == 1


# the key that scrambles the number


def test_with_another_key_nobody_gets_an_empty_account(make_page, google, caplog):
    account = enter(make_page(), google.allow()).json()
    changed = make_page(google_id_key="x" * 44)
    for who in (SAM, "2"):
        assert refusal(enter(changed, google.allow(who))) == (503, "google_unavailable")
    # the code was not used up, and the log says what to do about it
    assert google.asked == 1
    assert "DEPTHMAP_GOOGLE_ID_KEY was changed" in caplog.text
    named = make_account(changed)
    assert refusal(add(changed, google, named)) == (503, "google_unavailable")
    # with the old key back, all is as it was
    assert enter(make_page(), google.allow()).json()["username"] == account["username"]


# the tables


@pytest.mark.parametrize("last", ["0011_sharing.sql", "0012_google_accounts.sql"])
def test_a_database_that_has_one_of_the_two_last_files_gets_the_other(repo, monkeypatch, last):
    def start_with(files):
        monkeypatch.setattr("depthmap.migrate.migration_files", files)
        # Postgres looks for new files once in each start of the app
        repo._migrated = False
        with AccountStore(repo)._open() as run:
            return {row["name"] for row in run("SELECT name FROM schema_migrations").fetchall()}

    before = start_with(lambda dialect: [f for f in migration_files(dialect) if f[0] != last])
    assert start_with(migration_files) - before == {last}


# what must not get in


@pytest.mark.parametrize(
    "change",
    [
        {"aud": "another-app.apps.googleusercontent.com"},
        {"aud": [CLIENT, "another-app.apps.googleusercontent.com"]},
        {"azp": "another-app.apps.googleusercontent.com"},
        {"iss": "https://accounts.example.com"},
        {"exp": 1},
        {"exp": None},
        {"exp": "9999999999"},
        {"nonce": "another"},
        {"nonce": None},
        {"nonce": "\u00e9\ud800"},
        {"sub": ""},
        {"sub": None},
    ],
)
def test_a_wrong_token_opens_nothing(page, google, change, caplog):
    google.change = change
    assert refusal(enter(page, google.allow())) == (400, "google_sign_in_failed")
    assert next(iter(change)) in caplog.text
    assert SAM not in caplog.text


def test_a_code_works_once(page, google):
    body = google.allow()
    assert enter(page, body).status_code == 201
    assert refusal(enter(page, body)) == (400, "google_sign_in_failed")


def test_a_code_from_another_browser_opens_nothing(page, google):
    # someone sends a link with their own code, to have others write in their account
    theirs = google.allow(verifier="a" * 43)
    assert refusal(enter(page, theirs | {"verifier": VERIFIER})) == (400, "google_sign_in_failed")


def test_another_page_cannot_use_it(make_page, google):
    # also not one that may call the API: Google sends people back to the first address alone
    page = make_page(cors_origins=f"{PAGE}, https://preview.example")
    account = make_account(page)
    for origin in ("https://evil.example", "https://preview.example", PAGE + "/", "null", ""):
        headers = bearer(account) | {"Origin": origin}
        for path in ("/sessions/google", "/me/google"):
            body = google.allow() | {"password": PASSWORD}
            assert page.post(path, json=body, headers=headers).status_code == 403
    assert google.asked == 0


def test_the_address_to_come_back_to_is_the_servers(page, google):
    # a code that Google sent to another address, and a request that asks for that address
    theirs = google.allow(page="https://evil.example")
    body = theirs | {"redirect_uri": "https://evil.example/"}
    assert refusal(enter(page, body)) == (400, "google_sign_in_failed")


# Google is down, or slow


def no_connection():
    raise httpx.ConnectError("no")


@pytest.mark.parametrize(
    "reply",
    [
        no_connection,
        httpx.Response(500, text="<html>"),
        httpx.Response(200, json={}),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"id_token": None}),
        httpx.Response(200, json={"id_token": "e30.W10.sig"}),
        httpx.Response(200, json={"id_token": "only-one-part"}),
        httpx.Response(302, headers={"Location": "https://evil.example"}),
        httpx.Response(401, json={"error": "invalid_client"}),
        httpx.Response(400, json={"error": ["odd"]}),
    ],
)
def test_without_google_the_password_still_works(page, google, reply):
    account = make_account(page)
    google.reply = reply
    assert refusal(enter(page, google.allow())) == (503, "google_unavailable")
    assert page.post("/sessions", json=NAMED).status_code == 201
    assert answers(page, account) == 0


def test_waiting_for_google_leaves_threads_for_the_rest(page, google):
    go_on = Event()

    def slow():
        go_on.wait(10)
        raise httpx.ReadTimeout("slow")

    google.reply = slow
    with ThreadPoolExecutor(4) as pool:
        waiting = [pool.submit(enter, page, google.allow()) for _ in range(4)]
        while google.asked < 4:
            time.sleep(0.01)
        assert refusal(enter(page, google.allow())) == (503, "google_unavailable")
        go_on.set()
        assert {reply.result().status_code for reply in waiting} == {503}
    assert google.asked == 4


def test_tries_are_limited(page, google):
    replies = [enter(page, google.allow(str(n))).status_code for n in range(31)]
    assert replies == [201] * 30 + [429]


def test_the_number_is_stored_scrambled_and_nothing_is_logged(page, google, repo, caplog):
    caplog.set_level("DEBUG")
    body = google.allow()
    token = enter(page, body).json()["token"]
    with AccountStore(repo)._open() as run:
        stored = str([dict(row) for row in run("SELECT * FROM google_accounts").fetchall()])
    assert SAM not in stored
    for secret in (SAM, token, body["code"], VERIFIER, "client-secret-1", "secret-a", "k" * 44):
        assert secret not in caplog.text


def test_the_log_names_a_wrong_setting_but_never_quotes_google(page, google, caplog):
    for error in ("invalid_client", "Sam Smith <sam@example.com>"):
        google.reply = httpx.Response(401, json={"error": error, "error_description": "for Sam"})
        enter(page, google.allow())
    assert "status 401: invalid_client" in caplog.text
    assert "Sam" not in caplog.text
