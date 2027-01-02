from datetime import UTC, datetime, timedelta

import pytest
from conftest import StubProvider, add_guests, bearer
from fastapi.testclient import TestClient
from test_api import RISKY
from test_map import make_entry

from depthmap.accounts import token_hash
from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.map import ThemeAction
from depthmap.models import Person, Session, Usage
from depthmap.sharing import Invitation
from depthmap.store import PersonGone
from depthmap.store_accounts import AccountStore

SHARED = ["holding-back", "went-well"]
UNSHARED = "putting-off-task"
UNSHARED_LABEL = "Putting things off"
SECRET = "zanzibar"
PASSWORD = "four words are enough"
GONE = {"error": "not_found", "detail": "client not found"}
EMERGENCY = "Call 911 or 988. I do not read answers between sessions."


def add_person(repo, name, role="client", made_up=False):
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
    """Sharing is on. pat has answers, theo and tara are therapists, paul is another client."""
    add_person(repo, "pat")
    add_person(repo, "paul")
    add_person(repo, "theo", "therapist")
    add_person(repo, "tara", "therapist")
    write_answers(repo, "pat")
    return make_app()


def invite(app, name="theo"):
    """A therapist's invitation: its id and its code."""
    body = {"emergency": EMERGENCY, "told": True}
    reply = app.post("/therapist/invitations", json=body, headers=bearer(name))
    assert reply.status_code == 201, reply.json()
    return reply.json()["id"], reply.json()["code"]


CONSENT = "2027-01-02"


def accept(app, code, name="pat"):
    body = {"code": code, "consent_version": CONSENT}
    return app.post("/me/therapist", json=body, headers=bearer(name))


def put(app, share_id, body, name="pat", path=""):
    return app.put(f"/me/shares/{share_id}{path}", json=body, headers=bearer(name))


def release(app, share_id, entry_id, released=True, name="pat"):
    body = {"entry_id": entry_id, "released": released}
    return put(app, share_id, body, name, "/answers")


def release_all(app, share_id, name="pat"):
    """Every answer that the themes of the share allow. Gives how the tries ended."""
    entries = app.get("/entries?limit=100", headers=bearer(name)).json()
    return {entry["id"]: release(app, share_id, entry["id"], name=name) for entry in entries}


def share_with(app, client="pat", therapist="theo", themes=SHARED):
    """An accepted invitation, with these themes and every answer they allow shared."""
    reply = accept(app, invite(app, therapist)[1], client)
    assert reply.status_code == 201, reply.json()
    share_id = reply.json()["id"]
    assert put(app, share_id, {"themes": themes}, client).status_code == 200
    release_all(app, share_id, client)
    return share_id


def read_page(app, share_id, name="theo"):
    return app.get(f"/therapist/clients/{share_id}", headers=bearer(name))


def shown(app, share_id, name="theo"):
    return [answer["id"] for answer in read_page(app, share_id, name).json()["answers"]]


def refusal(reply):
    return reply.status_code, reply.json()["error"]


def views(app, name="pat"):
    return app.get("/me/sharing", headers=bearer(name)).json()["views"]


# what the therapist reads


def test_the_therapist_gets_the_shared_answers_and_no_other(app):
    reply = read_page(app, share_with(app))
    assert reply.status_code == 200
    body = reply.json()
    assert (body["name"], body["made_up"]) == ("pat", False)
    assert body["themes"] == [
        {
            "id": "holding-back",
            "label": "Holding something back",
            "clinical": "Unvoiced need or view",
            "kind": "pattern",
        },
        {
            "id": "went-well",
            "label": "Something that went well",
            "clinical": "Positive event",
            "kind": "helped",
        },
    ]
    expected = ["pat-s0", "pat-w0", "pat-s1", "pat-s2"]
    assert [moment["entry_id"] for moment in body["map"]["moments"]] == expected
    assert [answer["id"] for answer in body["answers"]] == expected
    assert (body["brief"]["total"], body["brief"]["recurring"][0]["count"]) == (4, 3)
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
    text = read_page(app, share_id).text
    assert "pat-s1" in text
    hidden = (UNSHARED, UNSHARED_LABEL, SECRET, "hidden", "pat-m", "pat-u0", "pat-s2", "pat-after")
    for word in (*hidden, "mentions-brother", "a follow-up", "id-pat", "id-theo"):
        assert word not in text, word
    # the list says how many answers were shared, and nothing about the rest
    (listed,) = app.get("/therapist/clients", headers=bearer("theo")).json()
    assert listed == {
        "share_id": share_id,
        "name": "pat",
        "made_up": False,
        "last_session_on": None,
        "next_session_on": None,
        "answers": 3,
        "new_answers": 0,
        "state": "sharing",
        "stopped_on": None,
        "version": read_page(app, share_id).json()["version"],
    }


def test_the_preview_is_what_the_therapist_gets(app):
    share_id = share_with(app)
    preview = app.get(f"/me/shares/{share_id}/preview", headers=bearer("pat")).json()
    theirs = read_page(app, share_id).json()
    assert preview["map"].pop("generated_at") != theirs["map"].pop("generated_at")
    assert preview == theirs
    other = app.get(f"/me/shares/{share_id}/preview", headers=bearer("paul"))
    assert (other.status_code, other.json()["detail"]) == (404, "share not found")


def test_fewer_themes_show_less_on_the_next_read(app):
    share_id = share_with(app)
    before = read_page(app, share_id).json()
    reply = put(app, share_id, {"themes": ["went-well"]})
    assert (reply.status_code, reply.json()["themes"], reply.json()["shown"]) == (
        200,
        ["went-well"],
        ["pat-w0"],
    )
    after = read_page(app, share_id).json()
    assert [theme["id"] for theme in after["themes"]] == ["went-well"]
    assert [moment["entry_id"] for moment in after["map"]["moments"]] == ["pat-w0"]
    assert "holding-back" not in read_page(app, share_id).text
    assert after["version"] != before["version"]
    (listed,) = app.get("/therapist/clients", headers=bearer("theo")).json()
    assert listed["answers"] == 1


def test_only_themes_on_the_persons_answers_can_be_shared(app):
    share_id = share_with(app)
    for themes in (["naming-a-need"], ["went-well", "no-such-theme"], ["went-well"] * 2):
        assert put(app, share_id, {"themes": themes}).status_code == 422, themes
    missing = put(app, "no-such-id", {"themes": SHARED})
    paul = put(app, share_id, {"themes": SHARED}, "paul")
    assert missing.status_code == paul.status_code == 404
    assert read_page(app, share_id).json()["themes"][0]["id"] == "holding-back"
    # the last theme can be taken back too
    assert put(app, share_id, {"themes": []}).json()["shown"] == []
    assert read_page(app, share_id).json()["answers"] == []


# answers are shared one by one


def test_an_accepted_invitation_shows_nothing(app):
    share_id = accept(app, invite(app)[1]).json()["id"]
    (listed,) = app.get("/therapist/clients", headers=bearer("theo")).json()
    assert (listed["answers"], listed["state"]) == (0, "nothing_shared")
    page = read_page(app, share_id)
    assert (page.json()["themes"], page.json()["answers"]) == ([], [])
    assert page.json()["brief"]["total"] == 0
    assert "pat-" not in page.text and "holding-back" not in page.text


def test_a_shared_theme_alone_shows_no_answer(app):
    share_id = accept(app, invite(app)[1]).json()["id"]
    assert put(app, share_id, {"themes": [*SHARED, UNSHARED]}).json()["shown"] == []
    page = read_page(app, share_id)
    assert (page.json()["themes"], page.json()["answers"]) == ([], [])
    # not even the name of a theme: nobody let an answer with it through
    for word in (*SHARED, UNSHARED, "pat-", SECRET):
        assert word not in page.text, word
    assert release(app, share_id, "pat-s1").json()["shown"] == ["pat-s1"]
    page = read_page(app, share_id)
    assert [answer["id"] for answer in page.json()["answers"]] == ["pat-s1"]
    assert "pat-s0" not in page.text and UNSHARED not in page.text


def test_an_answer_with_an_unshared_theme_cannot_be_let_through(app, repo):
    share_id = share_with(app)
    assert refusal(release(app, share_id, "pat-m0")) == (409, "theme_not_shared")
    assert sorted(repo.list_shares("id-pat")[0].released) == [
        "pat-s0",
        "pat-s1",
        "pat-s2",
        "pat-w0",
    ]
    # a follow-up to an answer that stays back could quote it, and one without a theme is not shared
    write(repo, "pat", "after", 2, ["went-well"], "a follow-up", to="pat-u0")
    write(repo, "pat", "bare", 9, [], "no theme was found")
    for entry_id in ("pat-after", "pat-bare"):
        assert refusal(release(app, share_id, entry_id)) == (409, "not_shareable")
    assert SECRET not in read_page(app, share_id).text


def test_an_answer_let_through_before_a_theme_was_taken_back_is_gone(app):
    share_id = share_with(app, themes=[*SHARED, UNSHARED])
    assert "pat-m0" in shown(app, share_id)
    reply = put(app, share_id, {"themes": SHARED}).json()
    assert "pat-m0" in reply["released"] and "pat-m0" not in reply["shown"]
    page = read_page(app, share_id)
    assert SECRET not in page.text and UNSHARED not in page.text
    assert "pat-m0" not in page.text
    # the page says that it would be back with the theme
    assert "pat-m0" in put(app, share_id, {"themes": [*SHARED, UNSHARED]}).json()["shown"]


def test_an_answer_can_be_taken_back(app):
    share_id = share_with(app)
    assert release(app, share_id, "pat-s1", released=False).status_code == 200
    assert shown(app, share_id) == ["pat-s0", "pat-w0", "pat-s2"]
    # also one that could not be shared now
    put(app, share_id, {"themes": ["went-well"]})
    assert "pat-s0" not in release(app, share_id, "pat-s0", released=False).json()["released"]


def test_an_answer_is_let_through_to_one_therapist_only(app):
    first = share_with(app)
    second = accept(app, invite(app, "tara")[1]).json()["id"]
    put(app, second, {"themes": SHARED})
    assert shown(app, second, "tara") == []
    release(app, second, "pat-w0")
    assert shown(app, second, "tara") == ["pat-w0"]
    assert len(shown(app, first)) == 4


def test_nobody_lets_through_someone_elses_answer_or_on_someone_elses_share(app, repo):
    write_answers(repo, "paul")
    share_id = share_with(app)
    assert release(app, share_id, "paul-s0").json()["detail"] == "entry not found"
    assert release(app, share_id, "no-such-id").status_code == 404
    assert release(app, share_id, "paul-s0", name="paul").json()["detail"] == "share not found"
    for name in ("theo", "tara"):
        assert release(app, share_id, "pat-s0", name=name).status_code == 404
    # also when the row is there, by whatever way: the rule only looks at the client's own answers
    repo.release_answer(share_id, "paul-s0", True)
    assert "paul-" not in read_page(app, share_id).text


def test_a_flagged_answer_cannot_be_let_through(app, repo):
    share_id = share_with(app)
    flagged = make_entry("pat-flagged", 30, ["went-well"], response=SECRET)
    repo.add(flagged.model_copy(update={"client_id": "id-pat", "analysis": None}))
    assert refusal(release(app, share_id, "pat-flagged")) == (409, "not_shareable")
    repo.release_answer(share_id, "pat-flagged", True)
    page = read_page(app, share_id)
    assert SECRET not in page.text and "pat-flagged" not in page.text
    assert page.json()["brief"]["total"] == 4


def test_a_deleted_answer_leaves_the_share(app, repo):
    share_id = share_with(app)
    assert app.delete("/entries/pat-s1", headers=bearer("pat")).status_code == 204
    assert shown(app, share_id) == ["pat-s0", "pat-w0", "pat-s2"]
    assert "pat-s1" not in repo.list_shares("id-pat")[0].released


def test_an_answer_goes_whole_and_without_what_the_model_said(app, repo):
    share_id = share_with(app)
    long = "I said sure. " * 40 + "And then I did not do it."
    entry = make_entry("pat-long", 20, ["went-well"], response=long)
    found = entry.analysis.model_copy(
        update={
            "client_emotion": "a guessed feeling",
            "candidate_themes": ["a model phrase"],
            "follow_up_question": "What did the model ask back?",
            "reflection": "What the model wrote to the client, in two sentences.",
        }
    )
    repo.add(entry.model_copy(update={"client_id": "id-pat", "analysis": found}))
    release(app, share_id, "pat-long")
    reply = read_page(app, share_id)
    answer = reply.json()["answers"][-1]
    assert answer["text"] == long
    for words in ("a guessed feeling", "a model phrase", "What did the model ask", "two sentences"):
        assert words not in reply.text
    for field in ("tone", "reflection", "follow_up_question", "valence", "confidence", "risk"):
        assert field not in reply.text


def take_back(repo, share_id):
    repo.end_share(share_id, "client", datetime.now(UTC))


def narrow(repo, share_id):
    repo.set_share_themes(share_id, ["went-well"])


def hold_one_back(repo, share_id):
    repo.release_answer(share_id, "pat-s0", False)


@pytest.mark.parametrize("change", [take_back, narrow, hold_one_back])
def test_a_page_read_while_the_share_changed_shows_what_is_shared_now(
    app, repo, monkeypatch, change
):
    share_id = share_with(app)
    read = repo.list

    def read_then_change(*arguments, **options):
        entries = read(*arguments, **options)
        change(repo, share_id)
        return entries

    monkeypatch.setattr(repo, "list", read_then_change)
    reply = read_page(app, share_id)
    if change is take_back:
        assert (reply.status_code, reply.json()) == (404, GONE)
    else:
        assert reply.status_code == 200 and "pat-w0" in reply.text
    assert "pat-s0" not in reply.text
    # read twice, and still one opening
    assert len(repo.list_views("id-pat", None)) == 1


def test_a_page_that_changes_at_every_read_is_not_shown(app, repo, monkeypatch):
    share_id = share_with(app)
    read = repo.list

    def read_then_change(*arguments, **options):
        entries = read(*arguments, **options)
        shared = "pat-s0" in repo.list_shares("id-pat")[0].released
        repo.release_answer(share_id, "pat-s0", not shared)
        return entries

    monkeypatch.setattr(repo, "list", read_then_change)
    reply = read_page(app, share_id)
    assert refusal(reply) == (503, "service_unavailable")
    assert "pat-" not in reply.text


# taking it back


def test_a_share_taken_back_looks_like_one_that_never_was(app):
    share_id = share_with(app)
    assert read_page(app, share_id).status_code == 200
    assert app.delete(f"/me/shares/{share_id}", headers=bearer("pat")).status_code == 204

    never = read_page(app, "no-such-id")
    assert (never.status_code, never.json()) == (404, GONE)
    after = read_page(app, share_id)
    assert (after.status_code, after.json()) == (404, GONE)
    dropped = app.delete(f"/therapist/clients/{share_id}", headers=bearer("theo"))
    assert (dropped.status_code, dropped.json()) == (404, GONE)
    assert app.delete(f"/me/shares/{share_id}", headers=bearer("pat")).status_code == 404


def test_an_invitation_that_was_not_used_can_be_taken_back(app):
    invitation_id, code = invite(app)
    path = f"/therapist/invitations/{invitation_id}"
    assert app.delete(path, headers=bearer("tara")).status_code == 404
    assert app.delete(path, headers=bearer("theo")).status_code == 204
    assert refusal(accept(app, code)) == (404, "wrong_invitation")
    assert refusal(app.get(f"/invitations/{code}")) == (404, "wrong_invitation")
    assert app.delete(path, headers=bearer("theo")).status_code == 404


def test_someone_else_cannot_take_a_share_back(app):
    share_id = share_with(app)
    assert app.delete(f"/me/shares/{share_id}", headers=bearer("paul")).status_code == 404
    assert read_page(app, share_id).status_code == 200


def test_a_therapist_can_let_a_client_go(app):
    share_id = share_with(app)
    other = app.delete(f"/therapist/clients/{share_id}", headers=bearer("tara"))
    assert (other.status_code, other.json()) == (404, GONE)
    assert app.delete(f"/therapist/clients/{share_id}", headers=bearer("theo")).status_code == 204
    assert read_page(app, share_id).json() == GONE
    assert app.get("/me/sharing", headers=bearer("pat")).json()["shares"] == []


# who may read


def test_another_therapist_gets_the_reply_for_a_share_that_never_was(app):
    share_id = share_with(app)
    reply = read_page(app, share_id, "tara")
    assert (reply.status_code, reply.json()) == (404, GONE)
    assert app.get("/therapist/clients", headers=bearer("tara")).json() == []
    assert views(app) == []


def test_the_therapist_routes_need_a_therapist(app):
    share_id = share_with(app)
    routes = [
        ("GET", "/therapist/clients"),
        ("GET", f"/therapist/clients/{share_id}"),
        ("PUT", f"/therapist/clients/{share_id}"),
        ("DELETE", f"/therapist/clients/{share_id}"),
        ("GET", "/therapist/invitations"),
        ("POST", "/therapist/invitations"),
        ("DELETE", "/therapist/invitations/any"),
    ]
    body = {"emergency": EMERGENCY, "told": True, "agreed": "mine"}
    for method, path in routes:
        client = app.request(method, path, json=body, headers=bearer("pat"))
        assert refusal(client) == (403, "not_a_therapist"), path
        for headers in ({}, bearer("wrong")):
            nobody = app.request(method, path, json=body, headers=headers)
            assert refusal(nobody) == (401, "not_signed_in"), path
    assert read_page(app, share_id).status_code == 200


def test_the_client_routes_need_a_token(app):
    share_id = share_with(app)
    routes = [
        ("GET", "/me/sharing"),
        ("POST", "/me/therapist"),
        ("PUT", f"/me/shares/{share_id}"),
        ("PUT", f"/me/shares/{share_id}/answers"),
        ("PUT", f"/me/shares/{share_id}/agenda"),
        ("DELETE", f"/me/shares/{share_id}"),
        ("GET", f"/me/shares/{share_id}/preview"),
    ]
    for method, path in routes:
        body = {
            "themes": SHARED,
            "code": "any",
            "consent_version": CONSENT,
            "entry_id": "pat-s0",
            "released": True,
            "text": "x",
        }
        reply = app.request(method, path, json=body)
        assert refusal(reply) == (401, "not_signed_in"), path


def test_an_invitation_that_was_not_used_shows_nothing(app):
    invitation_id, code = invite(app)
    for name in ("theo", "tara"):
        for guess in (invitation_id, code):
            reply = read_page(app, guess, name)
            assert (reply.status_code, reply.json()) == (404, GONE)
        assert app.get("/therapist/clients", headers=bearer(name)).json() == []
    assert app.get("/me/sharing", headers=bearer("pat")).json()["shares"] == []


# invitations


def test_an_invitation_is_read_without_an_account(app):
    _, code = invite(app)
    reply = app.get(f"/invitations/{code}")
    assert (reply.status_code, reply.json()["therapist"], reply.json()["made_up"]) == (
        200,
        "theo",
        False,
    )
    assert set(reply.json()) == {"therapist", "made_up", "emergency", "expires_at"}
    assert reply.json()["emergency"] == EMERGENCY


def test_an_invitation_needs_the_emergency_line_and_the_tick(app):
    for body in (
        {"emergency": EMERGENCY},
        {"emergency": EMERGENCY, "told": False},
        {"told": True},
        {"emergency": "  ", "told": True},
        {"emergency": "x" * 501, "told": True},
    ):
        reply = app.post("/therapist/invitations", json=body, headers=bearer("theo"))
        assert reply.status_code == 422, body
    assert app.get("/therapist/invitations", headers=bearer("theo")).json() == []


def test_an_invitation_works_once(app):
    _, code = invite(app)
    assert refusal(accept(app, code + "x")) == (404, "wrong_invitation")
    first = accept(app, f" {code} ")
    assert (first.status_code, first.json()["therapist"], first.json()["themes"]) == (
        201,
        "theo",
        [],
    )
    assert first.json()["emergency"] == EMERGENCY
    for name in ("pat", "paul"):
        assert refusal(accept(app, code, name)) == (404, "wrong_invitation")
    assert refusal(app.get(f"/invitations/{code}")) == (404, "wrong_invitation")
    assert read_page(app, first.json()["id"], "tara").status_code == 404
    assert app.get("/therapist/invitations", headers=bearer("theo")).json() == []


def test_an_invitation_stops_working_after_a_week(app, repo):
    now = datetime.now(UTC)
    for code, age in (("fresh", timedelta(days=6, hours=23)), ("old", timedelta(days=7))):
        repo.add_invitation(
            Invitation(
                id=f"invitation-{code}",
                therapist_id="id-theo",
                code_hash=token_hash(code),
                emergency=EMERGENCY,
                created_at=now - age,
            )
        )
    assert refusal(app.get("/invitations/old")) == (404, "wrong_invitation")
    assert refusal(accept(app, "old")) == (404, "wrong_invitation")
    assert accept(app, "fresh").status_code == 201
    # making a new one clears the old ones out
    invite(app)
    assert len(app.get("/therapist/invitations", headers=bearer("theo")).json()) == 1


def test_the_code_is_stored_as_its_hash_and_shown_once(app, repo):
    invitation_id, code = invite(app)
    (stored,) = repo.list_invitations("id-theo")
    assert stored.code_hash == token_hash(code)
    reply = app.get("/therapist/invitations", headers=bearer("theo"))
    (listed,) = reply.json()
    assert code not in reply.text and stored.code_hash not in reply.text
    expires = datetime.fromisoformat(listed["expires_at"]) - stored.created_at
    assert (listed["id"], listed["emergency"], expires) == (
        invitation_id,
        EMERGENCY,
        timedelta(days=7),
    )
    assert app.get("/therapist/invitations", headers=bearer("tara")).json() == []


def test_a_new_invitation_from_the_same_therapist_replaces_the_older_share(app):
    first = share_with(app)
    second = share_with(app, themes=["went-well"])
    assert read_page(app, first).status_code == 404
    clients = app.get("/therapist/clients", headers=bearer("theo")).json()
    assert [(client["share_id"], client["answers"]) for client in clients] == [(second, 1)]
    # a share with another therapist stays
    third = share_with(app, therapist="tara")
    assert read_page(app, second).status_code == read_page(app, third, "tara").status_code == 200


def test_guessing_codes_is_limited_per_address(app):
    guesses = [app.get(f"/invitations/guess-{n}").status_code for n in range(20)]
    guesses += [accept(app, f"guess-{n}").status_code for n in range(11)]
    assert guesses == [404] * 30 + [429]
    assert app.get("/invitations/one-more").status_code == 429


def test_a_person_has_ten_shares_at_most(app, repo):
    for n in range(10):
        add_person(repo, f"therapist-{n}", "therapist")
        share_with(app, therapist=f"therapist-{n}")
    assert accept(app, invite(app)[1]).status_code == 409
    # the invitation is not used up
    assert len(app.get("/therapist/invitations", headers=bearer("theo")).json()) == 1


def test_a_therapist_has_twenty_open_invitations_at_most(app):
    for _ in range(20):
        invite(app)
    body = {"emergency": EMERGENCY, "told": True}
    assert app.post("/therapist/invitations", json=body, headers=bearer("theo")).status_code == 409


def test_an_invitation_ends_with_the_therapists_account(app, repo):
    _, code = invite(app)
    assert app.delete("/me", headers=bearer("theo")).status_code == 204
    assert refusal(app.get(f"/invitations/{code}")) == (404, "wrong_invitation")
    assert refusal(accept(app, code)) == (404, "wrong_invitation")


# the log


def test_every_opening_of_a_page_is_in_the_log_and_nothing_else_is(app):
    share_id = share_with(app)
    app.get("/therapist/clients", headers=bearer("theo"))
    app.get(f"/me/shares/{share_id}/preview", headers=bearer("pat"))
    read_page(app, share_id, "tara")
    # the reply to new dates has counts in it and no answer
    typed = {"last_session_on": "2026-12-19", "agreed": "One thing"}
    counted = app.put(f"/therapist/clients/{share_id}", json=typed, headers=bearer("theo"))
    assert counted.json()["brief"]["total"] == 4
    assert "I went" not in counted.text and "What did you" not in counted.text
    assert views(app) == []

    read_page(app, share_id)
    put(app, share_id, {"themes": ["went-well"]})
    read_page(app, share_id)
    newest, oldest = views(app)
    assert (newest["therapist"], newest["themes"]) == ("theo", ["went-well"])
    assert (oldest["therapist"], oldest["themes"]) == ("theo", SHARED)
    assert newest["viewed_at"] > oldest["viewed_at"]
    assert views(app, "paul") == views(app, "theo") == []


def test_the_log_stays_when_the_share_is_taken_back(app):
    share_id = share_with(app)
    read_page(app, share_id)
    app.delete(f"/me/shares/{share_id}", headers=bearer("pat"))
    read_page(app, share_id)
    assert [view["therapist"] for view in views(app)] == ["theo"]


def test_my_sharing_lists_the_choices_with_their_answers(app):
    body = app.get("/me/sharing", headers=bearer("pat")).json()
    assert body == {
        "allowed": True,
        "choices": [
            {
                "id": "holding-back",
                "label": "Holding something back",
                "clinical": "Unvoiced need or view",
                "answers": 6,
            },
            {
                "id": UNSHARED,
                "label": UNSHARED_LABEL,
                "clinical": "Delaying a task",
                "answers": 4,
            },
            {
                "id": "went-well",
                "label": "Something that went well",
                "clinical": "Positive event",
                "answers": 1,
            },
        ],
        "shares": [],
        "ended": [],
        "views": [],
    }
    theirs = app.get("/me/sharing", headers=bearer("theo")).json()
    assert theirs == {"allowed": False, "choices": [], "shares": [], "ended": [], "views": []}


# the setting


def test_with_sharing_off_real_accounts_cannot_share(make_app, repo):
    add_person(repo, "pat")
    add_person(repo, "theo", "therapist")
    write_answers(repo, "pat")
    on = make_app()
    kept = share_with(on)
    _, code = invite(on)

    off = make_app(sharing=False)
    assert off.get("/health").json()["sharing"] is False
    assert on.get("/health").json()["sharing"] is True
    account = {"username": "newcomer", "password": PASSWORD, "therapist": True}
    # an account can be made, and it can do nothing yet
    token = off.post("/accounts", json=account).json()["token"]
    for name in (token, "theo"):
        for method, path in (("GET", "/therapist/clients"), ("POST", "/therapist/invitations")):
            body = {"emergency": EMERGENCY, "told": True}
            reply = off.request(method, path, json=body, headers=bearer(name))
            assert refusal(reply) == (403, "sharing_off")
    assert off.get("/me/sharing", headers=bearer("pat")).json()["allowed"] is False
    assert refusal(accept(off, code)) == (403, "sharing_off")
    assert refusal(off.get(f"/invitations/{code}")) == (404, "wrong_invitation")
    # what was shared while it was on is closed too
    assert refusal(read_page(off, kept)) == (403, "sharing_off")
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
    body = read_page(off, share_id, "ortiz").json()
    assert (body["name"], body["made_up"]) == ("Maya", True)
    assert views(off, "maya")[0]["therapist"] == "Ortiz"


def test_a_made_up_and_a_real_person_never_share(app, repo):
    add_person(repo, "maya", made_up=True)
    add_person(repo, "ortiz", "therapist", made_up=True)
    write_answers(repo, "maya")
    _, made_up_code = invite(app, "ortiz")
    _, real_code = invite(app)
    assert refusal(accept(app, made_up_code, "pat")) == (404, "wrong_invitation")
    assert refusal(accept(app, real_code, "maya")) == (404, "wrong_invitation")
    assert app.get("/therapist/clients", headers=bearer("theo")).json() == []
    assert app.get("/therapist/clients", headers=bearer("ortiz")).json() == []
    # both codes are still good for the right kind of client, whose page the other kind of
    # therapist never gets
    made_up_share = accept(app, made_up_code, "maya").json()["id"]
    real_share = accept(app, real_code, "pat").json()["id"]
    assert read_page(app, made_up_share, "theo").status_code == 404
    assert read_page(app, real_share, "ortiz").status_code == 404


def test_a_guest_cannot_share(app, repo):
    repo.add_person(Person(id="id-guest"))
    repo.add_session(Session(token_hash=token_hash("guest"), person_id="id-guest", expires_at=None))
    write_answers(repo, "guest")
    assert app.get("/me/sharing", headers=bearer("guest")).json()["allowed"] is False
    _, code = invite(app)
    assert refusal(accept(app, code, "guest")) == (403, "name_needed")
    # with an account the same person can, and takes the answers along
    account = {"username": "greta", "password": PASSWORD}
    token = app.post("/accounts", json=account, headers=bearer("guest")).json()["token"]
    assert accept(app, code, token).status_code == 201


def test_a_therapist_cannot_share(app):
    _, code = invite(app, "tara")
    for name in ("theo", "tara"):
        assert refusal(accept(app, code, name)) == (403, "sharing_off")


# accounts


def test_a_therapist_account_is_made_when_sharing_is_on(app):
    account = {"username": "newcomer", "password": PASSWORD, "therapist": True}
    reply = app.post("/accounts", json=account)
    assert (reply.status_code, reply.json()["role"]) == (201, "therapist")
    token = app.post("/sessions", json=account).json()["token"]
    assert app.get("/me", headers=bearer(token)).json()["role"] == "therapist"
    assert app.get("/therapist/clients", headers=bearer(token)).json() == []
    client = app.post("/accounts", json=account | {"username": "other", "therapist": False})
    assert client.json()["role"] == "client"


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


def test_a_made_up_person_cannot_become_an_account_or_ask(make_app, repo):
    add_person(repo, "maya", made_up=True)
    provider = StubProvider()
    app = make_app(provider)
    me = app.get("/me", headers=bearer("maya")).json()
    assert (me["username"], me["made_up_name"], me["role"]) == (None, "Maya", "client")
    for text in ("What do I avoid?", RISKY):
        reply = app.post("/ask", json={"question": text}, headers=bearer("maya"))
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
    assert read_page(app, share_id, "ortiz").status_code == 200


@pytest.mark.parametrize("path", ["/me/answers", "/me"])
def test_deleting_the_answers_or_the_account_ends_the_shares_and_the_log(app, repo, path):
    share_id = share_with(app)
    read_page(app, share_id)
    assert len(repo.list_views("id-pat", None)) == 1
    assert app.delete(path, headers=bearer("pat")).status_code == 204
    assert repo.list_shares("id-pat") == repo.list_views("id-pat", None) == []
    assert repo.list_clients("id-theo") == []
    reply = read_page(app, share_id)
    assert (reply.status_code, reply.json()) == (404, GONE)
    assert repo.list_views("id-pat", None) == []


def test_a_therapist_who_deletes_the_account_reads_nothing_and_the_log_stays(app, repo):
    share_id = share_with(app)
    read_page(app, share_id)
    assert app.delete("/me", headers=bearer("theo")).status_code == 204
    assert refusal(read_page(app, share_id)) == (401, "not_signed_in")
    assert repo.list_clients("id-theo") == []
    body = app.get("/me/sharing", headers=bearer("pat")).json()
    assert body["shares"] == []
    assert [view["therapist"] for view in body["views"]] == ["theo"]


def test_deleting_the_therapists_answers_leaves_their_clients(app, repo):
    share_id = share_with(app)
    assert app.delete("/me/answers", headers=bearer("theo")).status_code == 204
    assert read_page(app, share_id).status_code == 200


# the export


def test_the_export_has_the_shares_and_the_log(app):
    share_id = share_with(app)
    read_page(app, share_id)
    body = app.get("/me/export", headers=bearer("pat")).json()
    (share,) = body["shares"]
    assert (share["id"], share["therapist"], share["themes"], len(share["shown"])) == (
        share_id,
        "theo",
        SHARED,
        4,
    )
    assert body["views"] == views(app)


def test_the_therapists_export_has_nothing_of_a_client(app):
    share_id = share_with(app)
    read_page(app, share_id)
    reply = app.get("/me/export", headers=bearer("theo"))
    assert reply.json() == {
        "username": "theo",
        "name": None,
        "created_at": reply.json()["created_at"],
        "google_sign_in": False,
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
    assert repo.usage() == Usage(sessions=1, answers=8)
    days = repo.usage_by_day()
    assert (sum(day.answers for day in days), {day.sessions for day in days}) == (8, {1})


def test_a_browser_may_send_put():
    settings = Settings(_env_file=None, provider="fake")
    app = TestClient(create_app(settings, StubProvider()))
    asked = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "PUT"}
    reply = app.options("/me/shares/any", headers=asked)
    assert "PUT" in reply.headers["access-control-allow-methods"]


# a guest's answers that move into an account


def move(app, guest, name):
    return app.post("/me/guest", json={"guest_token": guest}, headers=bearer(name))


def test_moved_answers_follow_the_same_rule(app, repo):
    share_id = share_with(app)
    before = [moment["entry_id"] for moment in read_page(app, share_id).json()["map"]["moments"]]
    repo.add_person(Person(id="id-guest"))
    repo.add_session(Session(token_hash=token_hash("guest"), person_id="id-guest", expires_at=None))
    write(repo, "guest", "shared", 20, ["holding-back"])
    write(repo, "guest", "mixed", 21, ["holding-back", UNSHARED], SECRET)
    write(repo, "guest", "after", 22, ["holding-back"], f"about {SECRET}", to="guest-mixed")
    assert move(app, "guest", "pat").status_code == 204
    reply = read_page(app, share_id)
    after = [moment["entry_id"] for moment in reply.json()["map"]["moments"]]
    # an answer that moved is shared one by one, like any other
    assert after == before
    assert refusal(release(app, share_id, "guest-mixed")) == (409, "theme_not_shared")
    assert refusal(release(app, share_id, "guest-after")) == (409, "not_shareable")
    assert release(app, share_id, "guest-shared").status_code == 200
    reply = read_page(app, share_id)
    assert [answer["id"] for answer in reply.json()["answers"]] == [*before, "guest-shared"]
    assert SECRET not in reply.text


def test_a_therapists_account_takes_no_answers_over(app, repo):
    add_guests(repo, "guest")
    repo.add(make_entry("mine", 1, ["went-well"]).model_copy(update={"client_id": "guest"}))
    assert refusal(move(app, "guest", "theo")) == (403, "no_map")
    assert app.get("/me", headers=bearer("guest")).json()["answers"] == 1


def test_a_made_up_person_is_no_guest(app, repo):
    add_person(repo, "maya", made_up=True)
    write_answers(repo, "maya")
    assert refusal(move(app, "maya", "pat")) == (404, "not_found")
    with pytest.raises(PersonGone):
        AccountStore(repo).move_guest("id-maya", "id-pat")
    assert app.get("/me", headers=bearer("maya")).json()["answers"] == 8
    account = {"username": "sam", "password": PASSWORD}
    assert app.post("/accounts", json=account).status_code == 201
    signed_in = app.post("/sessions", json=account, headers=bearer("maya")).json()
    assert signed_in["guest_answers"] == 0
