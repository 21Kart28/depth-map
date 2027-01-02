"""Answering for a therapist: what a client gets back, and the line for the next session."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from conftest import StubProvider, bearer
from fastapi.testclient import TestClient
from test_api import RISKY
from test_follow_up import AskingProvider
from test_sharing_api import (
    EMERGENCY,
    SHARED,
    add_person,
    app,  # noqa: F401
    make_app,  # noqa: F401
    put,
    read_page,
    refusal,
    release,
    share_with,
    write_answers,
)

from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.providers import ProviderError
from depthmap.questions import NOT_BETWEEN_SESSIONS
from depthmap.safety.classifier import RiskClassification

ANSWER = {"question_id": "avoid-01", "response": "I put that task off again."}
LINE = "The weekend job. I want to know what I want first."


class Checking(StubProvider):
    """A provider whose risk check does what the test says: clear, flag or fail."""

    def __init__(self, check="clear"):
        super().__init__()
        self.check = check
        self.checked = 0

    def complete_json(self, system, user, schema):
        if schema is not RiskClassification:
            return super().complete_json(system, user, schema)
        self.checked += 1
        if self.check == "fail":
            raise ProviderError("down")
        found = {"categories": ["self_harm"] if self.check == "flag" else [], "passages": []}
        return super().complete_json(system, user, schema)._replace(text=json.dumps(found))


@pytest.fixture
def checked_app(repo):
    """An app in which a model takes part in the risk check, and the share of pat with theo."""

    def make(provider, **options):
        for name, role in (("pat", "client"), ("theo", "therapist")):
            add_person(repo, name, role)
        write_answers(repo, "pat")
        settings = Settings(
            _env_file=None, provider="fake", sharing=True, risk_classifier=True, **options
        )
        made = TestClient(create_app(settings, provider, repo))
        return made, share_with(made)

    return make


def send_line(app, share_id, text=LINE, name="pat"):  # noqa: F811
    return put(app, share_id, {"text": text}, name, "/agenda")


def on_page(app, share_id):  # noqa: F811
    return read_page(app, share_id).json()["agenda"]


# answers


def test_a_client_gets_themes_and_no_words_from_the_model(app, repo):  # noqa: F811
    share_with(app)
    reply = app.post("/entries", json=ANSWER, headers=bearer("pat"))
    assert reply.status_code == 201
    entry = reply.json()
    assert entry["analysis"]["themes"] == ["putting-off-task"]
    listed = app.get("/entries", headers=bearer("pat")).json()[0]
    alone = app.get(f"/entries/{entry['id']}", headers=bearer("pat")).json()
    for each in (entry, listed, alone):
        for field in ("tone", "reflection", "follow_up_question"):
            assert each["analysis"][field] is None, field
    stored = repo.get(entry["id"]).analysis
    assert (stored.reflection, stored.follow_up_question, stored.tone) == (None, None, None)
    # the same person without a therapist has the old journal
    other = app.post("/entries", json=ANSWER, headers=bearer("paul")).json()
    assert other["analysis"]["reflection"] and other["analysis"]["follow_up_question"]


def test_the_page_can_tell_who_answers_for_a_therapist(app):  # noqa: F811
    def client_now_and_once():
        me = app.get("/me", headers=bearer("pat")).json()
        return me["has_therapist"], me["was_client"]

    assert client_now_and_once() == (False, False)
    share_id = share_with(app)
    assert client_now_and_once() == (True, True)
    app.delete(f"/me/shares/{share_id}", headers=bearer("pat"))
    # another browser of theirs knows nothing of the share, and still has to show a client's screens
    assert client_now_and_once() == (False, True)
    app.delete("/me/answers", headers=bearer("pat"))
    assert client_now_and_once() == (False, False)


def test_what_the_model_wrote_before_the_invitation_is_not_shown_after_it(app):  # noqa: F811
    before = app.get("/entries", headers=bearer("pat")).json()
    assert all(entry["analysis"]["reflection"] for entry in before)
    share_id = share_with(app)
    after = app.get("/entries", headers=bearer("pat")).json()
    assert not any(entry["analysis"]["reflection"] for entry in after)
    # it is still there for someone who goes back to answering for themselves
    app.delete(f"/me/shares/{share_id}", headers=bearer("pat"))
    assert app.get("/entries", headers=bearer("pat")).json() == before


def test_no_model_asks_or_answers_a_client_between_sessions(make_app, repo):  # noqa: F811
    add_person(repo, "pat")
    add_person(repo, "theo", "therapist")
    provider = AskingProvider()
    app = make_app(provider)  # noqa: F811
    first = app.post("/entries", json=ANSWER, headers=bearer("pat")).json()
    assert first["analysis"]["follow_up_question"]
    body = {"follow_up_to": first["id"], "response": "I made tea."}
    share_id = share_with(app, themes=[])
    asked = len(provider.prompts)
    assert app.post("/entries", json=body, headers=bearer("pat")).status_code == 409
    for text in ("What do I avoid?", RISKY):
        reply = app.post("/ask", json={"question": text}, headers=bearer("pat"))
        assert refusal(reply) == (403, "no_replies")
        assert reply.json()["resources"]
    assert len(provider.prompts) == asked
    app.delete(f"/me/shares/{share_id}", headers=bearer("pat"))
    assert app.post("/entries", json=body, headers=bearer("pat")).status_code == 201


def test_five_questions_are_not_asked_between_sessions(app):  # noqa: F811
    def asked(name):
        """Every question the bank would give someone, by skipping the ones before it."""
        seen = []
        while len(seen) < 50:
            query = "&".join(f"skip={each}" for each in seen)
            found = app.get(f"/questions/next?{query}", headers=bearer(name)).json()["id"]
            if found in seen:
                break
            seen.append(found)
        return set(seen)

    assert len(NOT_BETWEEN_SESSIONS) == 5
    # one of them is asked only where a clinician turned it on
    assert asked("pat") >= NOT_BETWEEN_SESSIONS - {"thought-04"}
    share_with(app)
    assert not NOT_BETWEEN_SESSIONS & asked("pat")


def test_a_new_client_is_asked_the_two_easy_questions_first(app, repo):  # noqa: F811
    add_person(repo, "nora")

    def asked(query=""):
        return app.get(f"/questions/next{query}", headers=bearer("nora")).json()["id"]

    assert asked() == "rel-ep-01"
    share_with(app, client="nora", themes=[])
    assert asked() == "well-01"
    assert asked("?skip=well-01") == "func-02"
    assert asked("?skip=well-01&skip=func-02") not in ("well-01", "func-02")
    for question in ("well-01", "func-02"):
        assert asked() == question
        body = {"question_id": question, "response": f"Nothing much, {question}."}
        assert app.post("/entries", json=body, headers=bearer("nora")).status_code == 201
    assert asked() not in ("well-01", "func-02")


def test_the_fixed_reply_has_the_therapists_own_instructions(app, repo):  # noqa: F811
    share_with(app)
    body = ANSWER | {"response": RISKY}
    reply = app.post("/entries", json=body, headers=bearer("pat")).json()
    assert reply["emergency_instructions"] == EMERGENCY
    assert reply["paragraphs"][-1].endswith(EMERGENCY)
    assert reply["resources"]
    # the rest of it is the same as for everyone
    other = app.post("/entries", json=body, headers=bearer("paul")).json()
    assert other["emergency_instructions"] is None
    assert reply["paragraphs"][:-1] == other["paragraphs"]


def test_the_therapist_is_not_told_about_a_flagged_answer(app):  # noqa: F811
    share_id = share_with(app)
    before = read_page(app, share_id).json()
    rows = app.get("/therapist/clients", headers=bearer("theo")).json()
    app.post("/entries", json=ANSWER | {"response": RISKY}, headers=bearer("pat"))
    after = read_page(app, share_id).json()
    for page in (before, after):
        page["map"].pop("generated_at")
    assert after == before
    assert app.get("/therapist/clients", headers=bearer("theo")).json() == rows


# the line for the next session


def test_a_checked_line_reaches_the_therapist(checked_app, repo):
    provider = Checking()
    app, share_id = checked_app(provider)  # noqa: F811
    stored = len(repo.list("id-pat", limit=None))
    reply = send_line(app, share_id)
    assert (reply.status_code, reply.json()["sent"], reply.json()["reason"]) == (200, True, "sent")
    assert (reply.json()["safe_response"], reply.json()["lines"]) == (None, None)
    assert provider.checked == 1
    assert on_page(app, share_id) == LINE
    assert app.get("/me/sharing", headers=bearer("pat")).json()["shares"][0]["agenda"] == LINE
    # a line is no answer: no theme was looked for in it and it is not among the answers
    assert len(repo.list("id-pat", limit=None)) == stored
    cleared = put(app, share_id, {"text": None}, path="/agenda").json()
    assert (cleared["sent"], cleared["reason"], cleared["lines"]) == (False, "cleared", None)
    assert on_page(app, share_id) is None


@pytest.mark.parametrize("how", ["phrase", "model"])
def test_a_flagged_line_reaches_nobody_and_takes_the_earlier_one_back(checked_app, repo, how):
    provider = Checking()
    app, share_id = checked_app(provider)  # noqa: F811
    send_line(app, share_id)
    provider.check = "flag" if how == "model" else "clear"
    text = RISKY if how == "phrase" else "I do not see a way on from here."
    reply = send_line(app, share_id, text).json()
    assert (reply["sent"], reply["reason"], reply["agenda"]) == (False, "flagged", None)
    assert reply["safe_response"]["emergency_instructions"] == EMERGENCY
    assert reply["lines"]["resources"] == reply["safe_response"]["resources"]
    page = read_page(app, share_id)
    assert page.json()["agenda"] is page.json()["agenda_at"] is None
    for words in (text, LINE, "flag", "risk"):
        assert words not in page.text, words
    assert text not in app.get("/therapist/clients", headers=bearer("theo")).text
    # the reply says it was saved, so the client finds it among their own answers, and cannot let
    # the therapist see it
    kept = repo.list("id-pat", limit=1)[0]
    assert (kept.response, kept.question_id, kept.analysis) == (text, "agenda", None)
    assert refusal(release(app, share_id, kept.id)) == (409, "not_shareable")
    assert on_page(app, share_id) is None


def test_a_flagged_first_line_changes_nothing_the_therapist_can_see(app):  # noqa: F811
    share_id = share_with(app)
    before = read_page(app, share_id).json()
    assert send_line(app, share_id, RISKY).json()["reason"] == "flagged"
    after = read_page(app, share_id).json()
    for page in (before, after):
        page["map"].pop("generated_at")
    assert after == before


def test_a_line_no_model_could_check_is_not_sent(checked_app):
    provider = Checking()
    app, share_id = checked_app(provider)  # noqa: F811
    send_line(app, share_id)
    provider.check = "fail"
    reply = send_line(app, share_id, "Something new.").json()
    assert (reply["sent"], reply["reason"], reply["agenda"]) == (False, "not_checked", LINE)
    assert reply["safe_response"] is None and reply["lines"]["resources"]
    page = read_page(app, share_id)
    assert page.json()["agenda"] == LINE and "Something new." not in page.text
    # the phrase lists need no model
    assert send_line(app, share_id, RISKY).json()["reason"] == "flagged"
    assert on_page(app, share_id) is None


def test_a_line_over_the_days_limit_is_not_sent(checked_app):
    app, share_id = checked_app(Checking(), daily_model_answers=1)  # noqa: F811
    assert send_line(app, share_id).json()["reason"] == "sent"
    assert send_line(app, share_id, "Something new.").json()["reason"] == "not_checked"
    assert on_page(app, share_id) == LINE


def test_a_line_has_a_length_and_an_owner(app):  # noqa: F811
    share_id = share_with(app)
    for text in ("", "   ", "x" * 501):
        reply = send_line(app, share_id, text)
        # whoever typed it gets the crisis lines with the error
        assert reply.status_code == 422 and reply.json()["resources"]
    for name in ("paul", "theo"):
        assert send_line(app, share_id, name=name).status_code == 404
    assert on_page(app, share_id) is None


def test_a_line_for_a_share_that_ended_meanwhile_goes_nowhere(checked_app, repo):
    provider = Checking()
    app, share_id = checked_app(provider)  # noqa: F811
    check = provider.complete_json

    def stop_sharing(*args):
        repo.end_share(share_id, "client", datetime.now(UTC))
        return check(*args)

    provider.complete_json = stop_sharing
    assert send_line(app, share_id).status_code == 404
    assert repo.list_shares("id-pat") == []


# dates and what was agreed


def test_a_therapist_enters_the_sessions_and_the_client_reads_them(app):  # noqa: F811
    share_id = share_with(app)
    last = (datetime.now(UTC) - timedelta(days=3)).date()
    after = last + timedelta(days=14)
    body = {"last_session_on": str(last), "next_session_on": str(after), "agreed": " One thing. "}
    path = f"/therapist/clients/{share_id}"
    reply = app.put(path, json=body, headers=bearer("theo"))
    assert (reply.status_code, reply.json()["agreed"]) == (200, "One thing.")
    assert reply.json()["brief"]["since"] == str(last)
    (share,) = app.get("/me/sharing", headers=bearer("pat")).json()["shares"]
    assert (share["last_session_on"], share["next_session_on"], share["agreed"]) == (
        str(last),
        str(after),
        "One thing.",
    )
    assert share["agreed_at"]
    # only what was sent changes, and null clears
    app.put(path, json={"agreed": None}, headers=bearer("theo"))
    page = read_page(app, share_id).json()
    assert (page["agreed"], page["agreed_at"], page["last_session_on"]) == (None, None, str(last))


def test_a_wrong_day_and_someone_elses_client_are_refused(app):  # noqa: F811
    share_id = share_with(app)
    path = f"/therapist/clients/{share_id}"
    later = (datetime.now(UTC) + timedelta(days=3)).date()
    for body in (
        {"last_session_on": str(later)},
        {"last_session_on": "0206-12-19"},
        {"next_session_on": "19 December"},
        {"agreed": "x" * 501},
    ):
        assert app.put(path, json=body, headers=bearer("theo")).status_code == 422, body
    assert app.put(path, json={"agreed": "mine"}, headers=bearer("tara")).status_code == 404
    assert read_page(app, share_id).json()["agreed"] is None


def test_a_line_ends_with_the_session_it_was_for(app, repo):  # noqa: F811
    share_id = share_with(app)
    path = f"/therapist/clients/{share_id}"
    today = datetime.now(UTC)
    repo.set_agenda(share_id, LINE, today - timedelta(days=2))
    for days, kept in ((2, True), (1, False)):
        body = {"last_session_on": str((today - timedelta(days=days)).date())}
        reply = app.put(path, json=body, headers=bearer("theo")).json()
        assert (on_page(app, share_id) == LINE) == (reply["agenda"] == LINE) == kept, days


def test_the_client_sees_what_the_therapist_sees_and_it_is_not_logged(app):  # noqa: F811
    share_id = share_with(app)
    send_line(app, share_id)
    mine = app.get(f"/me/shares/{share_id}/preview", headers=bearer("pat"))
    assert app.get("/me/sharing", headers=bearer("pat")).json()["views"] == []
    theirs = read_page(app, share_id)
    pages = [mine.json(), theirs.json()]
    for page in pages:
        page["map"].pop("generated_at")
    assert pages[0] == pages[1]
    assert {theme["id"] for theme in pages[0]["themes"]} == set(SHARED)
    for name in ("paul", "theo"):
        reply = app.get(f"/me/shares/{share_id}/preview", headers=bearer(name))
        assert reply.status_code == 404
