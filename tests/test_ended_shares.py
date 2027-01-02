"""A share that one of the two ended, and a page that is open while the client changes something."""

from datetime import UTC, datetime, timedelta

import pytest
from conftest import bearer
from test_api import RISKY
from test_client_answers import send_line
from test_sharing_api import (  # noqa: F401
    EMERGENCY,
    GONE,
    SECRET,
    SHARED,
    UNSHARED,
    add_person,
    app,
    make_app,
    put,
    read_page,
    release,
    share_with,
    views,
    write,
)

from depthmap.map import ThemeAction


def rows(app, name="theo"):  # noqa: F811
    return app.get("/therapist/clients", headers=bearer(name)).json()


def sharing(app, name="pat"):  # noqa: F811
    return app.get("/me/sharing", headers=bearer(name)).json()


def stop(app, share_id, name="pat"):  # noqa: F811
    return app.delete(f"/me/shares/{share_id}", headers=bearer(name))


def drop(app, share_id, name="theo"):  # noqa: F811
    return app.delete(f"/therapist/clients/{share_id}", headers=bearer(name))


def read_again(app, share_id, name="theo"):  # noqa: F811
    path = f"/therapist/clients/{share_id}?is_open=true"
    return app.get(path, headers=bearer(name))


# the end


def test_the_therapist_is_told_that_a_client_stopped_and_nothing_else(app):  # noqa: F811
    share_id = share_with(app)
    send_line(app, share_id)
    typed = {"last_session_on": "2026-12-19", "agreed": "One small thing"}
    app.put(f"/therapist/clients/{share_id}", json=typed, headers=bearer("theo"))
    assert stop(app, share_id).status_code == 204
    (row,) = rows(app)
    ended_at = datetime.fromisoformat(row.pop("stopped_on"))
    assert datetime.now(UTC) - ended_at < timedelta(minutes=1)
    assert row == {
        "share_id": share_id,
        "name": "pat",
        "made_up": False,
        "last_session_on": None,
        "next_session_on": None,
        "answers": 0,
        "new_answers": 0,
        "state": "stopped",
        "version": None,
    }
    assert read_page(app, share_id).json() == GONE
    assert read_again(app, share_id).json() == GONE
    # for the client nothing was ended by someone else, and another therapist hears nothing
    assert sharing(app)["ended"] == []
    assert rows(app, "tara") == []


def test_the_client_is_told_that_the_therapist_ended_it(app, repo):  # noqa: F811
    share_id = share_with(app)
    answers = app.get("/me", headers=bearer("pat")).json()["answers"]
    assert drop(app, share_id).status_code == 204
    found = sharing(app)
    (ended,) = found["ended"]
    assert (found["shares"], ended["therapist"]) == ([], "theo")
    assert app.get("/me", headers=bearer("pat")).json()["answers"] == answers
    # the therapist knows, and has no line for it
    assert rows(app) == []
    assert repo.list_shares("id-pat") == []


@pytest.mark.parametrize("end", [stop, drop])
def test_what_was_in_an_ended_share_is_gone(app, repo, end):  # noqa: F811
    share_id = share_with(app)
    send_line(app, share_id)
    end(app, share_id)
    (ended,) = repo.list_ended("id-pat")
    assert ended.model_dump(exclude={"ended_at"}) == {
        "id": share_id,
        "client_id": "id-pat",
        "therapist_id": "id-theo",
        "ended_by": "client" if end is stop else "therapist",
        "client_name": "pat",
        "therapist_name": "theo",
        "client_made_up": False,
    }
    # a second try finds nothing to end
    assert end(app, share_id).status_code == 404
    assert not repo.end_share(share_id, "client", datetime.now(UTC))
    assert len(repo.list_ended("id-pat")) == 1


@pytest.mark.parametrize("end, side", [(stop, "theo"), (drop, "pat")])
def test_the_note_stays_for_thirty_days(app, repo, end, side):  # noqa: F811
    def told():
        return rows(app) if side == "theo" else sharing(app)["ended"]

    for days, kept in ((29, 1), (31, 0)):
        share_id = share_with(app)
        by = "client" if end is stop else "therapist"
        repo.end_share(share_id, by, datetime.now(UTC) - timedelta(days=days))
        assert len(told()) == kept, days
        assert len(repo.list_ended("id-pat")) == kept


def test_an_old_note_that_nobody_looks_at_goes_when_the_app_starts(app, repo, make_app):  # noqa: F811
    for name, days in (("pat", 31), ("paul", 29)):
        share_id = share_with(app, name, themes=[])
        repo.end_share(share_id, "client", datetime.now(UTC) - timedelta(days=days))
    with make_app():
        assert repo.list_ended("id-pat") == []
        assert len(repo.list_ended("id-paul")) == 1


def test_a_new_invitation_takes_the_note_away(app, repo):  # noqa: F811
    stop(app, share_with(app))
    second = share_with(app)
    assert [(row["share_id"], row["state"]) for row in rows(app)] == [(second, "sharing")]
    assert repo.list_ended("id-pat") == []


@pytest.mark.parametrize("name", ["pat", "theo"])
@pytest.mark.parametrize("end", [stop, drop, None])
def test_after_a_deleted_account_nothing_stays(app, repo, name, end):  # noqa: F811
    share_id = share_with(app)
    if end:
        end(app, share_id)
    assert app.delete("/me", headers=bearer(name)).status_code == 204
    assert repo.list_ended("id-pat") == repo.list_ended("id-theo") == []
    if name == "pat":
        assert rows(app) == []
    else:
        assert (sharing(app)["ended"], sharing(app)["shares"]) == ([], [])


def test_deleted_answers_end_the_share_like_a_stop(app, repo):  # noqa: F811
    share_with(app)
    app.delete("/me/answers", headers=bearer("pat"))
    assert [(row["name"], row["state"]) for row in rows(app)] == [("pat", "stopped")]
    assert repo.list_shares("id-pat") == []


# a page that is open


def version(app, share_id):  # noqa: F811
    """What an open page asks for every few seconds."""
    return next(row["version"] for row in rows(app) if row["share_id"] == share_id)


def test_every_change_the_therapist_can_see_changes_the_version(app, repo):  # noqa: F811
    write(repo, "pat", "bare", 20, ["went-well"], "one more")
    share_id = share_with(app)
    assert version(app, share_id) == read_page(app, share_id).json()["version"]

    def act(action, theme, **payload):
        repo.add_action(
            ThemeAction(client_id="id-pat", theme_id=theme, action=action, payload=payload)
        )

    changes = {
        "a line": lambda: send_line(app, share_id),
        "a flagged line": lambda: send_line(app, share_id, RISKY),
        "an answer taken back": lambda: release(app, share_id, "pat-s0", released=False),
        "an answer shared": lambda: release(app, share_id, "pat-s0"),
        "a theme taken off": lambda: app.put(
            "/entries/pat-bare/themes", json={"themes": ["holding-back"]}, headers=bearer("pat")
        ),
        "an answer deleted": lambda: app.delete("/entries/pat-s1", headers=bearer("pat")),
        "a mark": lambda: act("mark", "holding-back", entry_ids=["pat-s0"], effect="helped"),
        "a theme taken back": lambda: put(app, share_id, {"themes": ["went-well"]}),
        "a new name": lambda: app.put("/me/name", json={"name": "Pat B."}, headers=bearer("pat")),
    }
    before = version(app, share_id)
    for what, change in changes.items():
        change()
        now = version(app, share_id)
        assert now != before, what
        # looking again is no change
        assert version(app, share_id) == now == read_page(app, share_id).json()["version"], what
        before = now


def test_what_the_client_does_out_of_sight_does_not_change_the_version(app, repo):  # noqa: F811
    share_id = share_with(app)
    write(repo, "pat", "new", 21, ["friendships"], SECRET)
    before = rows(app)
    actions = [
        ("rename", UNSHARED, {"label": "hidden name"}),
        ("mark", "holding-back", {"entry_ids": ["pat-m0"], "effect": "helped"}),
        ("link", "holding-back", {"into": UNSHARED, "label": "hidden link"}),
    ]
    for action, theme, payload in actions:
        repo.add_action(
            ThemeAction(client_id="id-pat", theme_id=theme, action=action, payload=payload)
        )
    send_line(app, share_id, RISKY)
    app.delete("/entries/pat-u0", headers=bearer("pat"))
    # a theme shared whose answers are not
    put(app, share_id, {"themes": [*SHARED, "friendships"]})
    assert rows(app) == before


def test_an_open_page_that_reads_again_is_one_opening(app, repo):  # noqa: F811
    share_id = share_with(app, themes=["went-well"])
    read_page(app, share_id)
    put(app, share_id, {"themes": SHARED})
    release(app, share_id, "pat-s0")
    assert "pat-s0" in read_again(app, share_id).text
    (view,) = views(app)
    # the line says all that was in sight in this opening
    assert view["themes"] == ["went-well", "holding-back"]
    put(app, share_id, {"themes": ["went-well"]})
    assert "pat-s0" not in read_again(app, share_id).text
    assert views(app) == [view]
    read_page(app, share_id)
    assert len(views(app)) == 2


def test_reading_again_without_an_opening_is_one(app, repo):  # noqa: F811
    share_id = share_with(app)
    assert read_again(app, share_id).status_code == 200
    assert len(views(app)) == 1
    # one from yesterday is over
    other = share_with(app, therapist="tara")
    repo.view_share(other, "id-tara", datetime.now(UTC) - timedelta(hours=13))
    read_again(app, other, "tara")
    assert [view["therapist"] for view in views(app)] == ["tara", "tara", "theo"]


# a line that was held back


def held_back(app, name="pat"):  # noqa: F811
    return sharing(app, name)["shares"][0]["unsent_agenda_at"]


def test_a_flagged_line_leaves_a_note_for_the_client_only(app):  # noqa: F811
    share_id = share_with(app)
    assert held_back(app) is None
    reply = send_line(app, share_id, RISKY).json()
    assert reply["unsent_agenda_at"] == held_back(app) != None  # noqa: E711
    for text in (read_page(app, share_id).text, str(rows(app))):
        assert "unsent" not in text
    # the words are not in it
    assert RISKY not in app.get("/me/sharing", headers=bearer("pat")).text
    assert send_line(app, share_id).json()["unsent_agenda_at"] is None
    assert held_back(app) is None


def test_the_note_ends_with_the_session_the_line_was_for(app, repo):  # noqa: F811
    share_id = share_with(app)
    path, now = f"/therapist/clients/{share_id}", datetime.now(UTC)

    def session(name, days):
        day = (now + timedelta(days=days)).date()
        app.put(path, json={name: str(day)}, headers=bearer("theo"))

    repo.hold_agenda_back(share_id, now - timedelta(days=3))
    for days, kept in ((2, True), (0, True), (-1, False), (-5, True)):
        # one planned for before the line was written is not the one it was for
        session("next_session_on", days)
        assert bool(held_back(app)) == kept, days
    session("last_session_on", -3)
    assert held_back(app)
    session("last_session_on", -2)
    assert held_back(app) is None
    assert repo.list_shares("id-pat")[0].unsent_agenda_at is None


# names


def test_people_read_the_name_someone_chose(app, repo):  # noqa: F811
    name = {"name": "  Dr. Ana\n Ortiz "}
    me = app.put("/me/name", json=name, headers=bearer("theo")).json()
    assert (me["name"], me["username"]) == ("Dr. Ana Ortiz", "theo")
    app.put("/me/name", json={"name": "Pat"}, headers=bearer("pat"))
    body = {"emergency": EMERGENCY, "told": True}
    code = app.post("/therapist/invitations", json=body, headers=bearer("theo")).json()["code"]
    assert app.get(f"/invitations/{code}").json()["therapist"] == "Dr. Ana Ortiz"
    share_id = share_with(app)
    assert read_page(app, share_id).json()["name"] == rows(app)[0]["name"] == "Pat"
    found = sharing(app)
    assert found["shares"][0]["therapist"] == found["views"][0]["therapist"] == "Dr. Ana Ortiz"
    drop(app, share_id)
    assert sharing(app)["ended"][0]["therapist"] == "Dr. Ana Ortiz"
    assert app.get("/me/export", headers=bearer("pat")).json()["name"] == "Pat"


def test_a_name_is_one_line_of_sixty_letters(app, repo):  # noqa: F811
    for name in ("", "   ", "x" * 61, "\u202e"):
        reply = app.put("/me/name", json={"name": name}, headers=bearer("pat"))
        assert reply.status_code == 422, name
    for name, kept in (("Zo\u00eb O\u2019Neil", "Zo\u00eb O\u2019Neil"), ("a\u202eb\0c", "abc")):
        reply = app.put("/me/name", json={"name": name}, headers=bearer("pat"))
        assert reply.json()["name"] == kept
    add_person(repo, "maya", made_up=True)
    made_up = app.put("/me/name", json={"name": "Someone"}, headers=bearer("maya"))
    assert made_up.status_code == 403


def test_an_account_is_made_with_a_name_and_signs_in_with_the_other(app):  # noqa: F811
    account = {"username": "ana-o", "password": "four words are enough", "therapist": True}
    made = app.post("/accounts", json=account | {"name": "Dr. Ana Ortiz"}).json()
    assert (made["username"], made["name"]) == ("ana-o", "Dr. Ana Ortiz")
    guest = app.post("/guests", json={}).json()["token"]
    client = {"username": "pat-b", "password": "four words are enough", "name": "Pat B."}
    assert app.post("/accounts", json=client, headers=bearer(guest)).json()["name"] == "Pat B."
    wrong = app.post("/sessions", json={**account, "username": "Dr. Ana Ortiz"})
    assert wrong.status_code == 401
    assert app.post("/sessions", json=account).json()["name"] == "Dr. Ana Ortiz"


# the consent


def test_the_version_of_the_text_is_kept_with_the_share(app, repo):  # noqa: F811
    share_with(app)
    (share,) = sharing(app)["shares"]
    assert share["consent_version"] == "2027-01-02" and share["created_at"]
    for wrong in (None, "", "yes"):
        body = {"code": "any", "consent_version": wrong}
        assert app.post("/me/therapist", json=body, headers=bearer("pat")).status_code == 422
