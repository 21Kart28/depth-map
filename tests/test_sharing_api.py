from datetime import UTC, datetime, timedelta

import pytest
from conftest import StubProvider, bearer
from fastapi.testclient import TestClient
from test_api import RISKY
from test_map import make_entry

from depthmap.accounts import token_hash
from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.map import ThemeAction
from depthmap.models import Person, Session
from depthmap.sharing import Share

SHARED = ["holding-back", "went-well"]
UNSHARED = "putting-off-task"
UNSHARED_LABEL = "Putting off a task"
SECRET = "zanzibar"
PASSWORD = "four words are enough"
GONE = {"error": "not_found", "detail": "patient not found"}


def add_person(repo, name, role="patient", made_up=False):
    """Someone whose token is their name. The id is not, so a reply that has it can be caught."""
    person = Person(id=f"id-{name}", role=role)
    named = {"made_up_name": name.title()} if made_up else {"username": name}
    repo.add_person(person.model_copy(update=named))
    repo.add_session(Session(token_hash=token_hash(name), person_id=person.id, expires_at=None))


def write(repo, name, entry_id, day, themes, response=None, to=None):
    entry = make_entry(f"{name}-{entry_id}", day, themes, response=response)
    repo.add(entry.model_copy(update={"client_id": f"id-{name}", "follow_up_to": to}))


def write_answers(repo, name):
    """Three shared answers, three with a shared and an unshared theme, one fully unshared."""
    for n, day in enumerate((0, 7, 14)):
        write(repo, name, f"s{n}", day, ["holding-back"])
        write(repo, name, f"m{n}", day + 1, ["holding-back", UNSHARED], f"{SECRET} {n}")
    write(repo, name, "u0", 3, [UNSHARED], f"only {SECRET}")
    write(repo, name, "w0", 5, ["went-well"])


@pytest.fixture
def make_app(repo):
    def make(provider=None, **options):
        settings = Settings(_env_file=None, **({"provider": "fake", "sharing": True} | options))
        return TestClient(create_app(settings, provider or StubProvider(), repo))

    return make


@pytest.fixture
def app(make_app, repo):
    """Sharing is on. pat has answers, theo and tara are therapists, paul is another patient."""
    add_person(repo, "pat")
    add_person(repo, "paul")
    add_person(repo, "theo", "therapist")
    add_person(repo, "tara", "therapist")
    write_answers(repo, "pat")
    return make_app()


def invite(app, name="pat", themes=SHARED):
    reply = app.post("/me/shares", json={"themes": themes}, headers=bearer(name))
    assert reply.status_code == 201, reply.json()
    return reply.json()["id"], reply.json()["code"]


def redeem(app, code, name="theo"):
    return app.post("/therapist/patients", json={"code": code}, headers=bearer(name))


def share_with(app, patient="pat", therapist="theo", themes=SHARED):
    share_id, code = invite(app, patient, themes)
    assert redeem(app, code, therapist).status_code == 201
    return share_id


def read_map(app, share_id, name="theo"):
    return app.get(f"/therapist/patients/{share_id}/map", headers=bearer(name))


def refusal(reply):
    return reply.status_code, reply.json()["error"]


def views(app, name="pat"):
    return app.get("/me/sharing", headers=bearer(name)).json()["views"]


# what the therapist reads


def test_the_therapist_gets_the_shared_answers_and_no_other(app):
    reply = read_map(app, share_with(app))
    assert reply.status_code == 200
    body = reply.json()
    assert (body["name"], body["made_up"]) == ("pat", False)
    assert body["themes"] == [
        {"id": "holding-back", "label": "Holding something back"},
        {"id": "went-well", "label": "Something went well"},
    ]
    shown = ["pat-s0", "pat-w0", "pat-s1", "pat-s2"]
    assert [moment["entry_id"] for moment in body["map"]["moments"]] == shown
    (theme,) = body["map"]["themes"]
    assert (theme["id"], theme["count"]) == ("holding-back", 3)
    assert theme["entry_ids"] == ["pat-s0", "pat-s1", "pat-s2"]
    assert [passage["entry_id"] for passage in theme["passages"]] == theme["entry_ids"]
    assert theme["co_occurring"] == theme["contradicting_entry_ids"] == []
    assert body["map"]["candidates"] == []
    # the person's own Map has the two themes together, so the check above is not empty
    own = app.get("/map", headers=bearer("pat")).json()["themes"][0]
    assert (own["count"], own["co_occurring"][0]["id"]) == (6, UNSHARED)


def test_nothing_unshared_is_anywhere_in_the_reply(app, repo):
    actions = [
        ("rename", UNSHARED, {"label": "hidden name"}),
        ("mark", "holding-back", {"entry_ids": ["pat-m0"], "effect": "helped"}),
        ("link", "holding-back", {"into": UNSHARED, "label": "hidden link"}),
        ("add", "mentions-brother", {"label": "hidden theme", "entry_ids": ["pat-s2"]}),
    ]
    for action, theme, payload in actions:
        repo.add_action(
            ThemeAction(client_id="id-pat", theme_id=theme, action=action, payload=payload)
        )
    write(repo, "pat", "after", 2, ["went-well"], "a follow-up", to="pat-u0")
    share_id = share_with(app)
    text = read_map(app, share_id).text
    assert "pat-s1" in text
    hidden = (UNSHARED, UNSHARED_LABEL, SECRET, "hidden", "pat-m", "pat-u0", "pat-s2", "pat-after")
    for word in (*hidden, "mentions-brother", "a follow-up", "id-pat", "id-theo"):
        assert word not in text, word
    # the list says how many themes are shared, and nothing about the rest
    (listed,) = app.get("/therapist/patients", headers=bearer("theo")).json()
    assert listed == {
        "share_id": share_id,
        "name": "pat",
        "made_up": False,
        "themes": 2,
        "shared_since": listed["shared_since"],
        "changed_at": listed["changed_at"],
    }


def test_the_preview_is_what_the_therapist_gets(app):
    share_id = share_with(app)
    preview = app.get(f"/me/shares/{share_id}/preview", headers=bearer("pat")).json()
    theirs = read_map(app, share_id).json()
    assert preview["map"].pop("generated_at") != theirs["map"].pop("generated_at")
    assert preview == theirs
    other = app.get(f"/me/shares/{share_id}/preview", headers=bearer("paul"))
    assert (other.status_code, other.json()["detail"]) == (404, "share not found")


def test_fewer_themes_show_less_on_the_next_read(app):
    share_id = share_with(app)
    before = read_map(app, share_id).json()
    reply = app.put(f"/me/shares/{share_id}", json={"themes": ["went-well"]}, headers=bearer("pat"))
    assert (reply.status_code, reply.json()["themes"], reply.json()["answers"]) == (
        200,
        ["went-well"],
        1,
    )
    after = read_map(app, share_id).json()
    assert [theme["id"] for theme in after["themes"]] == ["went-well"]
    assert [moment["entry_id"] for moment in after["map"]["moments"]] == ["pat-w0"]
    assert "holding-back" not in read_map(app, share_id).text
    assert after["changed_at"] > before["changed_at"]
    (listed,) = app.get("/therapist/patients", headers=bearer("theo")).json()
    assert (listed["themes"], listed["changed_at"]) == (1, after["changed_at"])


def test_only_themes_on_the_persons_answers_can_be_shared(app):
    share_id = share_with(app)
    for themes in (["naming-a-need"], ["went-well", "no-such-theme"], [], ["went-well"] * 2):
        for method, path in (("POST", "/me/shares"), ("PUT", f"/me/shares/{share_id}")):
            reply = app.request(method, path, json={"themes": themes}, headers=bearer("pat"))
            assert reply.status_code == 422, themes
    put = app.put("/me/shares/no-such-id", json={"themes": SHARED}, headers=bearer("pat"))
    paul = app.put(f"/me/shares/{share_id}", json={"themes": SHARED}, headers=bearer("paul"))
    assert put.status_code == paul.status_code == 404
    assert read_map(app, share_id).json()["themes"][0]["id"] == "holding-back"


def take_back(repo, share_id):
    repo.delete_share(share_id)


def narrow(repo, share_id):
    repo.set_share_themes(share_id, ["went-well"], datetime.now(UTC))


@pytest.mark.parametrize("change", [take_back, narrow])
def test_a_share_changed_while_the_map_was_read_shows_nothing(app, repo, monkeypatch, change):
    share_id = share_with(app)
    read = repo.list

    def read_then_change(*arguments, **options):
        entries = read(*arguments, **options)
        change(repo, share_id)
        return entries

    monkeypatch.setattr(repo, "list", read_then_change)
    reply = read_map(app, share_id)
    assert (reply.status_code, reply.json()) == (404, GONE)
    assert "pat-s0" not in reply.text and "holding-back" not in reply.text


# taking it back


def test_a_share_taken_back_looks_like_one_that_never_was(app):
    share_id, code = invite(app)
    assert redeem(app, code).status_code == 201
    assert read_map(app, share_id).status_code == 200
    assert app.delete(f"/me/shares/{share_id}", headers=bearer("pat")).status_code == 204

    never = read_map(app, "no-such-id")
    assert (never.status_code, never.json()) == (404, GONE)
    after = read_map(app, share_id)
    assert (after.status_code, after.json()) == (404, GONE)
    assert app.get("/therapist/patients", headers=bearer("theo")).json() == []
    assert refusal(redeem(app, code)) == (404, "wrong_share_code")
    dropped = app.delete(f"/therapist/patients/{share_id}", headers=bearer("theo"))
    assert (dropped.status_code, dropped.json()) == (404, GONE)
    assert app.delete(f"/me/shares/{share_id}", headers=bearer("pat")).status_code == 404


def test_a_code_that_was_not_used_can_be_taken_back_too(app):
    share_id, code = invite(app)
    assert app.delete(f"/me/shares/{share_id}", headers=bearer("pat")).status_code == 204
    assert refusal(redeem(app, code)) == (404, "wrong_share_code")


def test_someone_else_cannot_take_a_share_back(app):
    share_id = share_with(app)
    assert app.delete(f"/me/shares/{share_id}", headers=bearer("paul")).status_code == 404
    assert read_map(app, share_id).status_code == 200


def test_a_therapist_can_let_a_patient_go(app):
    share_id = share_with(app)
    other = app.delete(f"/therapist/patients/{share_id}", headers=bearer("tara"))
    assert (other.status_code, other.json()) == (404, GONE)
    assert app.delete(f"/therapist/patients/{share_id}", headers=bearer("theo")).status_code == 204
    assert read_map(app, share_id).json() == GONE
    assert app.get("/me/sharing", headers=bearer("pat")).json()["shares"] == []


# who may read


def test_another_therapist_gets_the_reply_for_a_share_that_never_was(app):
    share_id = share_with(app)
    reply = read_map(app, share_id, "tara")
    assert (reply.status_code, reply.json()) == (404, GONE)
    assert app.get("/therapist/patients", headers=bearer("tara")).json() == []
    assert views(app) == []


def test_the_therapist_routes_need_a_therapist(app):
    share_id = share_with(app)
    routes = [
        ("GET", "/therapist/patients"),
        ("POST", "/therapist/patients"),
        ("GET", f"/therapist/patients/{share_id}/map"),
        ("DELETE", f"/therapist/patients/{share_id}"),
    ]
    for method, path in routes:
        patient = app.request(method, path, json={"code": "any"}, headers=bearer("pat"))
        assert refusal(patient) == (403, "not_a_therapist"), path
        for headers in ({}, bearer("wrong")):
            nobody = app.request(method, path, json={"code": "any"}, headers=headers)
            assert refusal(nobody) == (401, "not_signed_in"), path
    assert read_map(app, share_id).status_code == 200


def test_the_patient_routes_need_a_token(app):
    share_id = share_with(app)
    routes = [
        ("GET", "/me/sharing"),
        ("POST", "/me/shares"),
        ("PUT", f"/me/shares/{share_id}"),
        ("DELETE", f"/me/shares/{share_id}"),
        ("GET", f"/me/shares/{share_id}/preview"),
    ]
    for method, path in routes:
        reply = app.request(method, path, json={"themes": SHARED})
        assert refusal(reply) == (401, "not_signed_in"), path


def test_a_code_that_was_not_used_shows_nothing(app):
    share_id, _ = invite(app)
    for name in ("theo", "tara"):
        reply = read_map(app, share_id, name)
        assert (reply.status_code, reply.json()) == (404, GONE)
        assert app.get("/therapist/patients", headers=bearer(name)).json() == []


# codes


def test_a_code_works_once(app):
    share_id, code = invite(app)
    assert refusal(redeem(app, code + "x")) == (404, "wrong_share_code")
    first = redeem(app, f" {code} ")
    assert (first.status_code, first.json()["share_id"], first.json()["name"]) == (
        201,
        share_id,
        "pat",
    )
    for name in ("theo", "tara"):
        assert refusal(redeem(app, code, name)) == (404, "wrong_share_code")
    assert read_map(app, share_id, "tara").status_code == 404


def test_a_code_stops_working_after_a_week(app, repo):
    now = datetime.now(UTC)
    for code, age in (("fresh", timedelta(days=6, hours=23)), ("old", timedelta(days=7))):
        share = Share(
            id=f"share-{code}",
            patient_id="id-pat",
            code_hash=token_hash(code),
            themes=SHARED,
            created_at=now - age,
            changed_at=now - age,
        )
        repo.add_share(share)
    assert refusal(redeem(app, "old")) == (404, "wrong_share_code")
    assert read_map(app, "share-old").status_code == 404
    assert redeem(app, "fresh").status_code == 201


def test_the_code_is_stored_as_its_hash_and_shown_once(app, repo):
    share_id, code = invite(app)
    (stored,) = repo.list_shares("id-pat")
    assert stored.code_hash == token_hash(code)
    (listed,) = app.get("/me/sharing", headers=bearer("pat")).json()["shares"]
    assert code not in str(listed)
    expires = datetime.fromisoformat(listed["expires_at"]) - stored.created_at
    assert (listed["therapist"], listed["answers"], expires) == (None, 4, timedelta(days=7))
    redeem(app, code)
    (listed,) = app.get("/me/sharing", headers=bearer("pat")).json()["shares"]
    assert (listed["therapist"], listed["expires_at"]) == ("theo", None)
    assert repo.list_shares("id-pat")[0].code_hash is None


def test_a_new_code_for_the_same_therapist_replaces_the_older_share(app):
    first = share_with(app)
    second = share_with(app, themes=["went-well"])
    assert read_map(app, first).status_code == 404
    patients = app.get("/therapist/patients", headers=bearer("theo")).json()
    assert [(patient["share_id"], patient["themes"]) for patient in patients] == [(second, 1)]
    # a share with another therapist stays
    third = share_with(app, therapist="tara")
    assert read_map(app, second).status_code == read_map(app, third, "tara").status_code == 200


def test_guessing_codes_is_limited_per_address(app):
    codes = [redeem(app, f"guess-{n}").status_code for n in range(31)]
    assert codes == [404] * 30 + [429]


def test_a_person_has_ten_shares_at_most(app):
    for _ in range(10):
        invite(app)
    reply = app.post("/me/shares", json={"themes": SHARED}, headers=bearer("pat"))
    assert reply.status_code == 409


# the log


def test_every_read_of_a_map_is_in_the_log_and_nothing_else_is(app):
    share_id = share_with(app)
    app.get("/therapist/patients", headers=bearer("theo"))
    app.get(f"/me/shares/{share_id}/preview", headers=bearer("pat"))
    read_map(app, share_id, "tara")
    assert views(app) == []

    read_map(app, share_id)
    app.put(f"/me/shares/{share_id}", json={"themes": ["went-well"]}, headers=bearer("pat"))
    read_map(app, share_id)
    newest, oldest = views(app)
    assert (newest["therapist"], newest["themes"]) == ("theo", ["went-well"])
    assert (oldest["therapist"], oldest["themes"]) == ("theo", SHARED)
    assert newest["viewed_at"] > oldest["viewed_at"]
    assert views(app, "paul") == views(app, "theo") == []


def test_the_log_stays_when_the_share_is_taken_back(app):
    share_id = share_with(app)
    read_map(app, share_id)
    app.delete(f"/me/shares/{share_id}", headers=bearer("pat"))
    read_map(app, share_id)
    assert [view["therapist"] for view in views(app)] == ["theo"]


def test_my_sharing_lists_the_choices_with_their_answers(app):
    body = app.get("/me/sharing", headers=bearer("pat")).json()
    assert body == {
        "allowed": True,
        "choices": [
            {"id": "holding-back", "label": "Holding something back", "answers": 6},
            {"id": UNSHARED, "label": UNSHARED_LABEL, "answers": 4},
            {"id": "went-well", "label": "Something went well", "answers": 1},
        ],
        "shares": [],
        "views": [],
    }
    theirs = app.get("/me/sharing", headers=bearer("theo")).json()
    assert theirs == {"allowed": False, "choices": [], "shares": [], "views": []}


# the setting


def test_with_sharing_off_real_accounts_cannot_share(make_app, repo):
    add_person(repo, "pat")
    add_person(repo, "theo", "therapist")
    write_answers(repo, "pat")
    on = make_app()
    _, code = invite(on)
    kept = share_with(on)

    off = make_app(sharing=False)
    assert off.get("/health").json()["sharing"] is False
    assert on.get("/health").json()["sharing"] is True
    account = {"username": "newcomer", "password": PASSWORD, "therapist": True}
    assert refusal(off.post("/accounts", json=account)) == (403, "sharing_off")
    assert off.get("/me/sharing", headers=bearer("pat")).json()["allowed"] is False
    share = off.post("/me/shares", json={"themes": SHARED}, headers=bearer("pat"))
    assert refusal(share) == (403, "sharing_off")
    assert refusal(redeem(off, code)) == (403, "sharing_off")
    # what was shared while it was on is closed too
    assert refusal(read_map(off, kept)) == (403, "sharing_off")
    assert refusal(off.get("/therapist/patients", headers=bearer("theo"))) == (403, "sharing_off")
    assert views(off) == []
    # and the person can still take it back
    assert off.delete(f"/me/shares/{kept}", headers=bearer("pat")).status_code == 204


def test_with_sharing_off_made_up_people_still_share(make_app, repo):
    add_person(repo, "maya", made_up=True)
    add_person(repo, "ortiz", "therapist", made_up=True)
    write_answers(repo, "maya")
    off = make_app(sharing=False)
    assert off.get("/me/sharing", headers=bearer("maya")).json()["allowed"] is True
    share_id = share_with(off, "maya", "ortiz")
    body = read_map(off, share_id, "ortiz").json()
    assert (body["name"], body["made_up"]) == ("Maya", True)
    assert views(off, "maya")[0]["therapist"] == "Ortiz"


def test_a_made_up_and_a_real_person_never_share(app, repo):
    add_person(repo, "maya", made_up=True)
    add_person(repo, "ortiz", "therapist", made_up=True)
    write_answers(repo, "maya")
    made_up_share, made_up_code = invite(app, "maya")
    real_share, real_code = invite(app)
    assert refusal(redeem(app, made_up_code, "theo")) == (404, "wrong_share_code")
    assert refusal(redeem(app, real_code, "ortiz")) == (404, "wrong_share_code")
    assert read_map(app, made_up_share, "theo").status_code == 404
    assert read_map(app, real_share, "ortiz").status_code == 404
    # both codes are still good for the right kind of therapist
    assert redeem(app, made_up_code, "ortiz").status_code == 201
    assert redeem(app, real_code, "theo").status_code == 201


def test_a_guest_cannot_share(app, repo):
    repo.add_person(Person(id="id-guest"))
    repo.add_session(Session(token_hash=token_hash("guest"), person_id="id-guest", expires_at=None))
    write_answers(repo, "guest")
    assert app.get("/me/sharing", headers=bearer("guest")).json()["allowed"] is False
    reply = app.post("/me/shares", json={"themes": SHARED}, headers=bearer("guest"))
    assert refusal(reply) == (403, "sharing_off")


def test_a_therapist_cannot_share(app):
    reply = app.post("/me/shares", json={"themes": SHARED}, headers=bearer("theo"))
    assert refusal(reply) == (403, "sharing_off")


# accounts


def test_a_therapist_account_is_made_when_sharing_is_on(app):
    account = {"username": "newcomer", "password": PASSWORD, "therapist": True}
    reply = app.post("/accounts", json=account)
    assert (reply.status_code, reply.json()["role"]) == (201, "therapist")
    token = app.post("/sessions", json=account).json()["token"]
    assert app.get("/me", headers=bearer(token)).json()["role"] == "therapist"
    assert app.get("/therapist/patients", headers=bearer(token)).json() == []
    patient = app.post("/accounts", json=account | {"username": "other", "therapist": False})
    assert patient.json()["role"] == "patient"


def test_a_guest_with_answers_cannot_become_a_therapist(app, repo):
    guest = app.post("/guests", json={}).json()["token"]
    account = {"username": "newcomer", "password": PASSWORD, "therapist": True}
    empty = app.post("/guests", json={}).json()["token"]
    person = repo.find_person(token_hash(guest), datetime.now(UTC))
    repo.add(make_entry("theirs", 0, ["went-well"]).model_copy(update={"client_id": person.id}))
    reply = app.post("/accounts", json=account, headers=bearer(guest))
    assert refusal(reply) == (409, "has_answers")
    assert app.get("/me", headers=bearer(guest)).json()["answers"] == 1
    made = app.post("/accounts", json=account, headers=bearer(empty))
    assert (made.status_code, made.json()["role"]) == (201, "therapist")


def test_a_made_up_person_cannot_write_or_become_an_account(make_app, repo):
    add_person(repo, "maya", made_up=True)
    provider = StubProvider()
    app = make_app(provider)
    me = app.get("/me", headers=bearer("maya")).json()
    assert (me["username"], me["made_up_name"], me["role"]) == (None, "Maya", "patient")
    entry = {"question_id": "avoid-01", "response": "I put off the call again."}
    for path, body in (("/entries", entry), ("/ask", {"question": "What do I avoid?"})):
        for text in (body, body | {"response": RISKY, "question": RISKY}):
            reply = app.post(path, json=text, headers=bearer("maya"))
            assert refusal(reply) == (403, "made_up")
            # whoever types here gets the crisis lines like everyone else
            assert reply.json()["resources"]
    assert provider.calls == 0
    assert repo.list("id-maya") == []

    account = {"username": "maya", "password": PASSWORD}
    assert refusal(app.post("/accounts", json=account, headers=bearer("maya"))) == (403, "made_up")
    person = repo.find_person(token_hash("maya"), datetime.now(UTC))
    assert not repo.upgrade_guest(person.model_copy(update={"username": "maya"}))
    assert repo.find_account("maya") is None
    assert app.get("/me", headers=bearer("maya")).status_code == 200


# deleting


@pytest.mark.parametrize("path", ["/me/answers", "/me"])
def test_a_made_up_person_cannot_be_deleted(app, repo, path):
    add_person(repo, "maya", made_up=True)
    add_person(repo, "ortiz", "therapist", made_up=True)
    write_answers(repo, "maya")
    share_id = share_with(app, "maya", "ortiz")
    for name in ("maya", "ortiz"):
        assert refusal(app.delete(path, headers=bearer(name))) == (403, "made_up")
    assert read_map(app, share_id, "ortiz").status_code == 200


@pytest.mark.parametrize("path", ["/me/answers", "/me"])
def test_deleting_the_answers_or_the_account_ends_the_shares_and_the_log(app, repo, path):
    share_id = share_with(app)
    invite(app)
    read_map(app, share_id)
    assert len(repo.list_views("id-pat", None)) == 1
    assert app.delete(path, headers=bearer("pat")).status_code == 204
    assert repo.list_shares("id-pat") == repo.list_views("id-pat", None) == []
    assert repo.list_patients("id-theo") == []
    reply = read_map(app, share_id)
    assert (reply.status_code, reply.json()) == (404, GONE)
    assert repo.list_views("id-pat", None) == []


def test_a_therapist_who_deletes_the_account_reads_nothing_and_the_log_stays(app, repo):
    share_id = share_with(app)
    read_map(app, share_id)
    assert app.delete("/me", headers=bearer("theo")).status_code == 204
    assert refusal(read_map(app, share_id)) == (401, "not_signed_in")
    assert repo.list_patients("id-theo") == []
    body = app.get("/me/sharing", headers=bearer("pat")).json()
    assert body["shares"] == []
    assert [view["therapist"] for view in body["views"]] == ["theo"]


def test_deleting_the_therapists_answers_leaves_their_patients(app, repo):
    share_id = share_with(app)
    assert app.delete("/me/answers", headers=bearer("theo")).status_code == 204
    assert read_map(app, share_id).status_code == 200


# the export


def test_the_export_has_the_shares_and_the_log(app):
    share_id = share_with(app)
    read_map(app, share_id)
    body = app.get("/me/export", headers=bearer("pat")).json()
    (share,) = body["shares"]
    assert (share["id"], share["therapist"], share["themes"], share["answers"]) == (
        share_id,
        "theo",
        SHARED,
        4,
    )
    assert body["views"] == views(app)


def test_the_therapists_export_has_nothing_of_a_patient(app):
    share_id = share_with(app)
    read_map(app, share_id)
    reply = app.get("/me/export", headers=bearer("theo"))
    assert reply.json() == {
        "username": "theo",
        "created_at": reply.json()["created_at"],
        "entries": [],
        "theme_actions": [],
        "feedback": [],
        "shares": [],
        "views": [],
    }
    for word in ("pat", share_id, SECRET, "holding-back"):
        assert word not in reply.text
    for path in ("/entries", "/map"):
        text = app.get(path, headers=bearer("theo")).text
        assert "pat-" not in text and SECRET not in text


# the counts


def test_made_up_people_stay_out_of_the_counts(app, repo):
    add_person(repo, "maya", made_up=True)
    write_answers(repo, "maya")
    assert app.get("/usage").json() == {"sessions": 1, "answers": 8}
    days = repo.usage_by_day()
    assert (sum(day.answers for day in days), {day.sessions for day in days}) == (8, {1})


def test_a_browser_may_send_put():
    settings = Settings(_env_file=None, provider="fake")
    app = TestClient(create_app(settings, StubProvider()))
    asked = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "PUT"}
    reply = app.options("/me/shares/any", headers=asked)
    assert "PUT" in reply.headers["access-control-allow-methods"]
