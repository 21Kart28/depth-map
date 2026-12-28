"""Answering the question at the end of a reply: POST /entries with follow_up_to."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import StubProvider, add_guests, bearer, guest_client
from fastapi.testclient import TestClient
from test_api import ANSWER, RISKY, WaitingProvider, post_entry
from test_store import make_entry

from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.models import AnalysisOutput
from depthmap.providers import FakeEmbeddingProvider
from depthmap.store import QuestionGone

ANSWER_BACK = "I turned the phone over and washed the dishes."


class AskingProvider(StubProvider):
    """Asks something new each time, as a model does. The keyword program has one line."""

    name = "asking"

    def __init__(self, flagged=False):
        super().__init__()
        self.prompts = []
        self.checked = []
        self.flagged = flagged

    def complete_json(self, system, user, schema):
        reply = super().complete_json(system, user, schema)
        if schema is not AnalysisOutput:
            self.checked.append(user)
            found = {"categories": ["self_harm"] if self.flagged else [], "passages": []}
            return reply._replace(text=json.dumps(found))
        self.prompts.append(user)
        question = f"What did you do after call {len(self.prompts)}?"
        return reply._replace(
            text=json.dumps(json.loads(reply.text) | {"follow_up_question": question})
        )


@pytest.fixture
def make_asking(repo):
    def make(provider=None, embedder=None, **options):
        settings = Settings(_env_file=None, **({"provider": "fake"} | options))
        app = create_app(settings, provider or AskingProvider(), repo, embedder)
        return guest_client(app, repo)

    return make


def answer_back(client, entry_id, response=ANSWER_BACK, **options):
    body = {"follow_up_to": entry_id, "response": response}
    return client.post("/entries", json=body, **options)


def test_the_question_asked_back_is_the_one_stored_and_sent(make_asking):
    provider = AskingProvider()
    client = make_asking(provider)
    first = post_entry(client).json()
    assert first["follow_up_to"] is None
    reply = answer_back(client, first["id"])
    assert reply.status_code == 201
    second = reply.json()
    assert second["question_text"] == "What did you do after call 1?"
    assert second["question_id"] == first["question_id"]
    assert second["follow_up_to"] == first["id"]
    assert provider.prompts[1].endswith(
        f"Question: What did you do after call 1?\n\nAnswer: {ANSWER_BACK}"
    )
    assert client.get(f"/entries/{second['id']}").json() == second


def test_the_model_sees_the_answer_the_question_was_about(make_asking):
    provider = AskingProvider()
    # two later entries fill the places that the lookup has
    client = make_asking(provider, FakeEmbeddingProvider(), retrieval_k=2)
    first = post_entry(client).json()
    for _ in range(2):
        post_entry(client, response=ANSWER_BACK)
    answer_back(client, first["id"])
    assert provider.prompts[-1].count(ANSWER) == 1
    # in the place of one of them, so that the prompt gets no longer
    assert provider.prompts[-1].count(ANSWER_BACK) == 2


def test_without_an_embedder_the_model_still_sees_that_answer(make_asking):
    provider = AskingProvider()
    client = make_asking(provider)
    answer_back(client, post_entry(client).json()["id"])
    assert provider.prompts[-1].count(ANSWER) == 1


def test_an_entry_of_someone_else_looks_like_no_entry(make_asking, repo):
    add_guests(repo, "someone-else")
    provider = AskingProvider()
    client = make_asking(provider)
    theirs = post_entry(client, headers=bearer("someone-else")).json()
    unknown = answer_back(client, "no-such-id")
    assert unknown.status_code == 404
    assert (unknown.json()["error"], unknown.json()["detail"]) == ("not_found", "entry not found")
    # a NUL is no id at all, and Postgres would fail on it
    for entry_id in (theirs["id"], "", "\0"):
        reply = answer_back(client, entry_id)
        assert (reply.status_code, reply.json()) == (404, unknown.json())
    assert len(provider.prompts) == 1
    assert client.get("/entries").json() == []
    assert answer_back(TestClient(client.app), theirs["id"]).status_code == 401


@pytest.mark.parametrize(
    "body", [{}, {"question_id": "avoid-01", "follow_up_to": "any"}, {"follow_up_to": None}]
)
def test_an_answer_is_to_one_question(client, body):
    reply = client.post("/entries", json=body | {"response": ANSWER})
    assert reply.status_code == 422
    assert "send either question_id or follow_up_to" in reply.json()["detail"]


def test_nobody_is_asked_forever(make_asking):
    provider = AskingProvider()
    client = make_asking(provider)
    entry = post_entry(client).json()
    for _ in range(2):
        entry = answer_back(client, entry["id"]).json()
    reply = answer_back(client, entry["id"])
    assert (reply.status_code, reply.json()["error"]) == (409, "conflict")
    assert len(provider.prompts) == len(client.get("/entries").json()) == 3
    # a question from the bank starts a new chain
    assert answer_back(client, post_entry(client).json()["id"]).status_code == 201


def test_the_keyword_program_and_the_fixed_reply_ask_nothing(client, make_asking):
    keyword = post_entry(client).json()
    asking = make_asking()
    post_entry(asking, response=RISKY)
    flagged = client.get("/entries").json()[0]
    assert flagged["analysis"] is None
    for entry in (keyword, flagged):
        reply = answer_back(asking, entry["id"])
        assert (reply.status_code, reply.json()["error"]) == (409, "conflict")
        # refused, but someone in danger is still told where to call
        assert "resources" in answer_back(asking, entry["id"], RISKY).json()
    assert len(client.get("/entries").json()) == 2


@pytest.mark.parametrize("flagged_by", ["lists", "model"])
def test_a_flagged_follow_up_gets_the_fixed_reply_and_ends_the_chain(make_asking, repo, flagged_by):
    provider = AskingProvider()
    client = make_asking(provider, risk_classifier=True)
    first = post_entry(client).json()
    provider.flagged = flagged_by == "model"
    reply = answer_back(client, first["id"], RISKY if flagged_by == "lists" else ANSWER_BACK)
    assert reply.status_code == 201
    assert reply.json()["generated_by_model"] is False
    assert len(provider.prompts) == 1
    stored = repo.list()[0]
    assert (stored.follow_up_to, stored.analysis, stored.risk.flagged) == (first["id"], None, True)
    provider.flagged = False
    assert answer_back(client, stored.id).status_code == 409


def test_the_limits_count_a_follow_up_like_any_answer(make_asking):
    provider = AskingProvider()
    client = make_asking(provider, daily_model_answers=2, rate_limit_client=4)
    first = post_entry(client).json()["id"]
    assert answer_back(client, first).status_code == 201
    calls = provider.calls
    errors = [answer_back(client, first, "I slept.").json()["error"] for _ in range(3)]
    assert errors == ["daily_limit_reached", "daily_limit_reached", "too_many_requests"]
    assert "resources" in answer_back(client, first, RISKY).json()
    assert provider.calls == calls


def test_a_follow_up_leaves_the_next_question_alone(make_asking):
    client = make_asking()
    first = client.get("/questions/next").json()
    entry = post_entry(client, first["id"]).json()
    after = client.get("/questions/next").json()
    answer_back(client, answer_back(client, entry["id"]).json()["id"])
    assert client.get("/questions/next").json() == after != first
    assert client.get("/usage").json() == {"sessions": 1, "answers": 3}


def test_the_export_and_the_map_have_the_link_and_the_question(make_asking):
    client = make_asking()
    first = post_entry(client).json()
    second = answer_back(client, first["id"]).json()
    assert client.get("/me/export").json()["entries"] == [second, first]
    moments = client.get("/map").json()["moments"]
    assert [moment["question_text"] for moment in moments] == [
        first["question_text"],
        "What did you do after call 1?",
    ]


@pytest.mark.parametrize("path", ["/me/answers", "/me"])
def test_deleting_takes_the_follow_ups_too(make_asking, repo, path):
    client = make_asking()
    first = post_entry(client).json()
    second = answer_back(client, first["id"]).json()
    assert client.delete(path).status_code == 204
    assert repo.list("local", limit=None) == []
    assert repo.get(second["id"]) is None


def test_deleting_an_entry_takes_its_follow_ups_and_no_other(make_asking, repo):
    client = make_asking()
    other, first = post_entry(client, response="I slept.").json(), post_entry(client).json()
    second = answer_back(client, first["id"]).json()
    answer_back(client, second["id"], RISKY)
    assert client.delete(f"/entries/{first['id']}").status_code == 204
    assert client.get("/entries").json() == [other]


def test_deleting_a_follow_up_keeps_the_entry_it_was_about(make_asking):
    client = make_asking()
    first = post_entry(client).json()
    second = answer_back(client, first["id"]).json()
    assert client.delete(f"/entries/{second['id']}").status_code == 204
    assert client.get("/entries").json() == [first]


def test_a_follow_up_to_an_entry_that_is_gone_is_not_stored(repo):
    follow_up = make_entry().model_copy(update={"follow_up_to": "gone"})
    with pytest.raises(QuestionGone):
        repo.add(follow_up)
    assert repo.list() == []


@pytest.mark.parametrize("path, status", [("/me/answers", 409), ("/entries/{id}", 404)])
def test_a_follow_up_is_not_stored_when_its_entry_was_deleted_meanwhile(
    make_asking, settings, repo, path, status
):
    provider = WaitingProvider()
    client = guest_client(create_app(settings, provider, repo), repo, "someone")
    first = post_entry(make_asking(), headers=bearer("someone")).json()
    with ThreadPoolExecutor() as pool:
        reading = pool.submit(answer_back, client, first["id"])
        assert provider.asked.wait(10)
        assert client.delete(path.format(id=first["id"])).status_code == 204
        provider.may_answer.set()
    assert reading.result().status_code == status
    assert client.get("/me/export").json()["entries"] == []


def test_an_entry_a_model_may_not_see_has_no_question_to_answer(make_asking):
    entry = post_entry(make_asking()).json()
    # the danger check by the model was off when it was stored
    reply = answer_back(make_asking(risk_classifier=True), entry["id"])
    assert (reply.status_code, reply.json()["error"]) == (409, "conflict")


def test_no_earlier_entry_is_sent_when_the_lookup_is_off(make_asking):
    provider = AskingProvider()
    client = make_asking(provider, retrieval_k=0)
    answer_back(client, post_entry(client).json()["id"])
    assert ANSWER not in provider.prompts[-1]


def test_the_risk_check_reads_a_follow_up_with_its_question(make_asking):
    provider = AskingProvider()
    client = make_asking(provider, risk_classifier=True)
    answer_back(client, post_entry(client).json()["id"], "Most nights.")
    assert provider.checked == [
        f"Answer: {ANSWER}",
        "Question: What did you do after call 1?\n\nAnswer: Most nights.",
    ]


def test_a_question_about_danger_makes_its_answer_flagged(make_asking, repo):
    provider = AskingProvider()
    client = make_asking(provider, risk_classifier=True)
    first = post_entry(client).json()
    entry = repo.get(first["id"])
    entry.id = "asked"
    entry.analysis.follow_up_question = "How often do you think about hurting yourself?"
    repo.add(entry)
    calls = provider.calls
    reply = answer_back(client, "asked", "Every night.")
    assert reply.json()["generated_by_model"] is False
    assert provider.calls == calls
    stored = repo.list()[0]
    assert (stored.response, stored.risk.flagged) == ("Every night.", True)
    # the words that were found are the model's
    assert stored.risk.passages == []


def test_a_follow_up_sent_again_is_stored_once(make_asking):
    provider = AskingProvider()
    client = make_asking(provider)
    first = post_entry(client).json()
    second = answer_back(client, first["id"]).json()
    assert answer_back(client, first["id"]).json() == second
    assert len(provider.prompts) == 2
