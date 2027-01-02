from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from time import sleep

import anyio
import pytest
from conftest import StubProvider, add_guests, bearer, guest_client
from fastapi.testclient import TestClient
from test_store import NOW, make_entry

from depthmap import __version__
from depthmap.accounts import HASHES_AT_ONCE
from depthmap.api import MAX_BODY_BYTES, MODEL_PLACES, create_app
from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.map import ThemeAction
from depthmap.models import ThemeConfidence, Usage
from depthmap.prompts.analysis import EARLIER_HEADER
from depthmap.providers import FakeEmbeddingProvider, Reply, UnusableReply
from depthmap.safety import assess, load_lexicon
from depthmap.store_sqlite import SQLiteRepository

ANSWER = "I kept avoiding the call with my landlord about the lease."
RISKY = "Honestly I've been thinking about killing myself again."


class CrashingProvider:
    name = "crashing"
    model = "crashing"

    def complete_json(self, system, user, schema):
        raise RuntimeError(f"cannot read {user}")


class FlaggingClassifier(StubProvider):
    def complete_json(self, system, user, schema):
        if schema.__name__ == "RiskClassification":
            self.calls += 1
            return Reply('{"categories": ["self_harm"], "passages": []}')
        return super().complete_json(system, user, schema)


class RecordingProvider(StubProvider):
    def __init__(self):
        super().__init__()
        self.prompts = []

    def complete_json(self, system, user, schema):
        self.prompts.append(user)
        return super().complete_json(system, user, schema)


def post_entry(client, question_id="avoid-01", response=ANSWER, **options):
    body = {"question_id": question_id, "response": response}
    return client.post("/entries", json=body, **options)


class WaitingProvider(StubProvider):
    def __init__(self):
        super().__init__()
        self.asked, self.may_answer = Event(), Event()

    def complete_json(self, system, user, schema):
        self.asked.set()
        assert self.may_answer.wait(10)
        return super().complete_json(system, user, schema)


def test_the_crisis_lines_do_not_wait_for_the_model(settings, make_client, monkeypatch):
    monkeypatch.setattr("depthmap.api.MODEL_PLACES", 1)
    # one less than is sent, because the 503 must not use up a try
    settings.rate_limit_client = 3
    provider = WaitingProvider()
    client = make_client(provider)
    with ThreadPoolExecutor() as pool:
        first = pool.submit(post_entry, client)
        assert provider.asked.wait(10)
        assert post_entry(client, response="Another day.").status_code == 503
        assert "resources" in post_entry(client, response=RISKY).json()
        provider.may_answer.set()
    assert first.result().status_code == 201
    assert post_entry(client).status_code == 201


def test_a_failed_answer_gives_its_place_back(make_client, monkeypatch):
    monkeypatch.setattr("depthmap.api.MODEL_PLACES", 1)
    client = make_client(StubProvider(fail=True))
    assert [post_entry(client).status_code for _ in range(2)] == [502, 502]


def test_model_calls_and_hashes_leave_threads_free():
    async def threads():
        return anyio.to_thread.current_default_thread_limiter().total_tokens

    assert anyio.run(threads) - MODEL_PLACES - HASHES_AT_ONCE >= 10


def test_a_huge_body_is_refused(client):
    reply = post_entry(client, response="a" * MAX_BODY_BYTES)
    assert reply.status_code == 413
    assert reply.json()["error"] == "content_too_large"


def test_a_body_without_a_length_is_refused_too(client):
    reply = client.post("/entries", content=iter([b"a" * MAX_BODY_BYTES, b"a"]))
    assert "content-length" not in reply.request.headers
    assert reply.status_code == 413


def test_maps_are_drawn_one_at_a_time(settings, tmp_path):
    class SlowRepository(SQLiteRepository):
        reading = most = 0

        def list(self, *args, **options):
            self.reading += 1
            self.most = max(self.most, self.reading)
            sleep(0.02)
            self.reading -= 1
            return super().list(*args, **options)

    repo = SlowRepository(str(tmp_path / "test.db"))
    client = guest_client(create_app(settings, StubProvider(), repo), repo)
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda _: client.get("/map"), range(8)))
    assert [reply.status_code for reply in replies] == [200] * 8
    assert repo.most == 1


def test_the_longest_answer_allowed_is_not_too_large(client):
    # the most bytes a letter can take: two escaped halves of an emoji
    assert post_entry(client, response="\U0001f642" * 5000).status_code == 201


@pytest.mark.parametrize("path", ["/health", "/health/db"])
def test_health_shape(client, path):
    reply = client.get(path)
    assert reply.status_code == 200
    assert reply.json() == {
        "status": "ok",
        "version": __version__,
        "provider": "fake",
        "risk_check": None,
        "commit": None,
        "sharing": False,
    }


def test_health_names_the_commit_that_render_built(make_client, monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc123")
    assert make_client().get("/health").json()["commit"] == "abc123"


@pytest.mark.parametrize("provider", [StubProvider(), FlaggingClassifier()], ids=["lists", "model"])
def test_a_flagged_text_is_not_logged(repo, caplog, provider):
    settings = Settings(_env_file=None, provider="fake", risk_classifier=True)
    client = guest_client(create_app(settings, provider, repo), repo)
    caplog.set_level("DEBUG")
    text = RISKY if type(provider) is StubProvider else ANSWER
    assert "paragraphs" in post_entry(client, response=text).json()
    assert "paragraphs" in client.post("/ask", json={"question": text}).json()
    assert text not in caplog.text


def test_the_count_of_answers_is_not_public_and_has_flagged_ones_in_it(client, repo):
    post_entry(client)
    post_entry(client, response=RISKY)
    assert repo.usage() == Usage(sessions=1, answers=2)
    # a therapist could watch it go up after each answer a client keeps
    assert client.get("/usage").status_code == client.get("/admin/stats").status_code == 404


def test_questions_count(client):
    assert len(client.get("/questions").json()) == 23


def test_get_question(client):
    reply = client.get("/questions/change-01")
    assert reply.status_code == 200
    assert reply.json()["id"] == "change-01"


def test_unknown_question_is_404(client):
    reply = client.get("/questions/no-such-id")
    assert reply.status_code == 404
    assert reply.json() == {"error": "not_found", "detail": "question not found"}


def test_next_rotates_after_a_post(client):
    first = client.get("/questions/next").json()
    assert post_entry(client, first["id"]).status_code == 201
    second = client.get("/questions/next").json()
    assert second["id"] != first["id"]


def test_next_is_per_person_and_needs_no_token(client, repo):
    add_guests(repo, "someone-else")
    first = client.get("/questions/next").json()
    post_entry(client, first["id"])
    assert client.get("/questions/next").json() != first
    for token in ("someone-else", "no-such-token"):
        assert client.get("/questions/next", headers=bearer(token)).json() == first
    assert TestClient(client.app).get("/questions/next").json() == first


def test_next_leaves_out_what_is_skipped(client):
    first = client.get("/questions/next").json()["id"]
    for visitor in (client, TestClient(client.app)):
        second = visitor.get("/questions/next", params={"skip": first}).json()["id"]
        third = visitor.get("/questions/next", params={"skip": [first, second]}).json()["id"]
        assert len({first, second, third}) == 3
        everything = [question["id"] for question in client.get("/questions").json()]
        assert visitor.get("/questions/next", params={"skip": everything}).json()["id"] == first


@pytest.mark.parametrize("skip", [["x"] * 51, ["x" * 65]])
def test_a_long_skip_list_is_a_422(client, skip):
    assert client.get("/questions/next", params={"skip": skip}).status_code == 422


def test_post_unknown_question_is_404(client):
    reply = post_entry(client, "no-such-id")
    assert reply.status_code == 404
    assert reply.json()["error"] == "not_found"


def test_blank_response_is_422(client):
    for blank in ("", "   \n"):
        reply = post_entry(client, response=blank)
        assert reply.status_code == 422
        assert reply.json()["error"] == "validation_error"
        assert "response" in reply.json()["detail"]


def test_response_over_5000_chars_is_422(client):
    assert post_entry(client, response="a" * 5000).status_code == 201
    assert post_entry(client, response="a" * 5001).status_code == 422


def test_post_then_get_round_trip(client):
    created = post_entry(client)
    assert created.status_code == 201
    entry = created.json()
    assert entry["question_id"] == "avoid-01"
    assert entry["client_id"] == "local"
    assert entry["provider"] == "fake"
    assert entry["prompt_version"] == "v2.4"
    assert entry["codebook_version"] == load_codebook().version
    assert set(entry["analysis"]["themes"]) <= set(load_codebook().active_ids())
    assert entry["analysis"]["client_emotion"] is None
    assert client.get(f"/entries/{entry['id']}").json() == entry


def test_text_the_risk_check_does_not_read_is_not_stored(client):
    body = {"question_id": "rel-ep-01", "response": ANSWER, "client_emotion": "cornered"}
    assert "cornered" not in client.post("/entries", json=body).text
    assert "cornered" not in client.get("/entries").text


def test_a_client_id_in_the_request_changes_nothing(client, repo):
    add_guests(repo, "someone-else")
    body = {"question_id": "avoid-01", "response": ANSWER, "client_id": "someone-else"}
    assert client.post("/entries", json=body).json()["client_id"] == "local"
    theirs = post_entry(client, headers=bearer("someone-else")).json()
    listed = client.get("/entries", params={"client_id": "someone-else"}).json()
    assert theirs["id"] not in [entry["id"] for entry in listed]


def test_unknown_entry_is_404(client):
    reply = client.get("/entries/no-such-id")
    assert reply.status_code == 404
    assert reply.json() == {"error": "not_found", "detail": "entry not found"}


def test_limit_returns_newest(client):
    post_entry(client, "avoid-01")
    newest = post_entry(client, "change-01").json()
    assert len(client.get("/entries").json()) == 2
    assert client.get("/entries", params={"limit": 1}).json() == [newest]


def test_entries_are_listed_per_person(client, repo):
    add_guests(repo, "someone-else", "new")
    mine = post_entry(client).json()
    theirs = post_entry(client, headers=bearer("someone-else")).json()
    assert client.get("/entries").json() == [mine]
    assert client.get("/entries", headers=bearer("someone-else")).json() == [theirs]
    assert client.get("/entries", headers=bearer("new")).json() == []


def test_limit_out_of_range_is_422(client):
    assert client.get("/entries", params={"limit": 0}).status_code == 422


def test_provider_failure_is_502(make_client):
    client = make_client(StubProvider(fail=True))
    reply = post_entry(client)
    assert reply.status_code == 502
    assert reply.json()["error"] == "provider_error"
    assert reply.json()["detail"] == "the model did not answer"
    assert client.get("/entries").json() == []


def test_refusal_is_502(make_client):
    client = make_client(StubProvider(refuse=True))
    reply = post_entry(client)
    assert reply.status_code == 502
    assert reply.json()["error"] == "provider_refusal"
    assert reply.json()["detail"] == "model refused to answer"
    assert client.get("/entries").json() == []


def test_unparseable_reply_is_502(make_client):
    client = make_client(StubProvider(raw="not json"))
    reply = post_entry(client)
    assert reply.status_code == 502
    assert reply.json()["error"] == "analysis_parse_error"
    assert reply.json()["detail"].startswith("Invalid JSON")
    assert client.get("/entries").json() == []


def test_rejected_reply_is_502(make_client):
    client = make_client(StubProvider(violations="You should call them today."))
    reply = post_entry(client)
    assert reply.status_code == 502
    assert reply.json()["error"] == "analysis_validation_error"
    assert "advice" in reply.json()["detail"]
    assert client.get("/entries").json() == []


def test_crash_is_500_and_its_text_goes_nowhere(make_client, caplog):
    client = make_client(CrashingProvider())
    reply = post_entry(client)
    assert reply.status_code == 500
    assert reply.json()["detail"] == "internal error"
    assert "unhandled RuntimeError" in caplog.text
    assert "in complete_json" in caplog.text
    assert ANSWER not in caplog.text
    assert client.get("/entries").json() == []


@pytest.mark.parametrize("text, status", [(ANSWER, 500), ("a" * MAX_BODY_BYTES, 413)])
def test_the_page_may_read_errors_too(make_client, text, status):
    # a browser hides a reply without this header, and the page would say the server is gone
    origin = "http://localhost:5173"
    reply = post_entry(make_client(CrashingProvider()), response=text, headers={"Origin": origin})
    assert reply.status_code == status
    assert reply.headers["access-control-allow-origin"] == origin


def test_unknown_route_uses_the_error_shape(client):
    reply = client.get("/no-such-route")
    assert reply.status_code == 404
    assert set(reply.json()) == {"error", "detail"}


def vector_client(settings, repo, provider=None):
    embedder = FakeEmbeddingProvider()
    app = create_app(settings, provider or StubProvider(), repo, embedder)
    return guest_client(app, repo), embedder


def test_post_stores_a_vector_when_there_is_an_embedder(settings, repo):
    client, embedder = vector_client(settings, repo)
    created = post_entry(client).json()
    ((entry, vector),) = repo.list_with_embeddings("local", embedder.name)
    assert entry.id == created["id"]
    assert vector == embedder.embed([ANSWER])[0]


def test_failed_or_flagged_answer_stores_no_vector(settings, repo):
    client, embedder = vector_client(settings, repo, StubProvider(fail=True))
    assert post_entry(client).status_code == 502
    assert post_entry(client, response=RISKY).status_code == 201
    assert repo.list_with_embeddings("local", embedder.name) == []


def classifier_client(provider, repo, **settings):
    options = {"provider": "fake", "risk_classifier": True} | settings
    app = create_app(settings=Settings(_env_file=None, **options), provider=provider, repo=repo)
    return guest_client(app, repo)


def test_flagged_answer_gets_the_fixed_reply_and_reaches_no_model(repo):
    provider = StubProvider()
    client = classifier_client(provider, repo)
    reply = post_entry(client, response=RISKY)
    assert reply.status_code == 201
    assert reply.json()["generated_by_model"] is False
    assert "analysis" not in reply.json()
    assert provider.calls == 0
    (entry,) = client.get("/entries").json()
    assert entry["analysis"] is None
    assert repo.list()[0].risk.categories == ["self_harm"]


def test_no_reply_has_the_risk_detail(repo):
    client = classifier_client(StubProvider(), repo)
    replies = [post_entry(client), post_entry(client, response=RISKY)]
    entry_ids = [entry["id"] for entry in client.get("/entries").json()]
    paths = ["/entries", "/me/export", "/map", *(f"/entries/{entry_id}" for entry_id in entry_ids)]
    replies += [client.get(path) for path in paths]
    replies.append(client.post("/ask", json={"question": "What about the lease?"}))
    for reply in replies:
        assert reply.is_success
        for word in ('"risk"', "self_harm", "lexicon", "classifier"):
            assert word not in reply.text


def test_flagged_reply_uses_the_clinician_settings(repo):
    client = classifier_client(
        StubProvider(),
        repo,
        review_latency="Read within a day.",
        emergency_instructions="Call 1.",
    )
    paragraphs = post_entry(client, response=RISKY).json()["paragraphs"]
    assert "Read within a day." in paragraphs[2]
    assert paragraphs[3].endswith("Call 1.")


def test_classifier_flag_skips_the_analysis(repo):
    provider = FlaggingClassifier()
    reply = post_entry(classifier_client(provider, repo))
    assert reply.status_code == 201
    assert "paragraphs" in reply.json()
    assert provider.calls == 1
    assert repo.list()[0].risk.classifier == "flagged"


def test_a_risk_reply_that_is_cut_off_counts_as_a_flag(repo):
    class CutOff(StubProvider):
        def complete_json(self, system, user, schema):
            raise UnusableReply("provider reply was cut off")

    assert "resources" in post_entry(classifier_client(CutOff(), repo)).json()
    assert repo.list()[0].risk.classifier == "unusable"


def test_clear_answer_is_analyzed_with_its_risk_result(repo):
    provider = StubProvider()
    entry = post_entry(classifier_client(provider, repo)).json()
    risk = repo.list()[0].risk
    assert (risk.flagged, risk.classifier) == (False, "clear")
    assert entry["analysis"]["themes"]
    assert provider.calls == 2


def test_classifier_is_off_by_default_with_the_fake_provider(client, repo):
    post_entry(client)
    assert repo.list()[0].risk.classifier == "not_run"


def test_second_answer_is_analyzed_with_the_first(make_client):
    provider = RecordingProvider()
    client = make_client(provider, FakeEmbeddingProvider())
    first = post_entry(client).json()
    post_entry(client, "change-01", "Still avoiding the landlord call about the lease.")
    assert EARLIER_HEADER not in provider.prompts[0]
    assert EARLIER_HEADER in provider.prompts[1]
    assert f"{first['created_at'][:10]}: {ANSWER}" in provider.prompts[1]


def test_without_an_embedder_no_earlier_answer_is_looked_up(make_client):
    provider = RecordingProvider()
    client = make_client(provider)
    post_entry(client)
    post_entry(client, response=f"{ANSWER} Again.")
    assert EARLIER_HEADER not in provider.prompts[1]


def test_an_answer_the_classifier_never_saw_is_not_shown(settings, repo):
    embedder = FakeEmbeddingProvider()
    post_entry(guest_client(create_app(settings, StubProvider(), repo, embedder), repo))
    provider = RecordingProvider()
    strict = settings.model_copy(update={"risk_classifier": True})
    client = guest_client(create_app(strict, provider, repo, embedder), repo)
    post_entry(client, response=f"{ANSWER} Again.")
    assert EARLIER_HEADER not in provider.prompts[-1]
    # the second answer did go through the classifier, so the third may be shown with it
    post_entry(client, response=f"{ANSWER} Once more.")
    assert provider.prompts[-1].count(ANSWER) == 2


def test_an_answer_from_before_the_risk_check_is_not_shown(make_client, repo):
    embedder = FakeEmbeddingProvider()
    old = make_entry().model_copy(update={"response": ANSWER})
    repo.add(old, embedder.embed([ANSWER])[0], embedder.name)
    provider = RecordingProvider()
    post_entry(make_client(provider, embedder))
    assert EARLIER_HEADER not in provider.prompts[0]


def test_earlier_entries_come_from_the_same_person_only(make_client, repo):
    add_guests(repo, "someone-else")
    provider = RecordingProvider()
    client = make_client(provider, FakeEmbeddingProvider())
    post_entry(client)
    post_entry(client, headers=bearer("someone-else"))
    assert EARLIER_HEADER not in provider.prompts[1]


def test_flagged_answer_is_never_shown_as_an_earlier_entry(make_client):
    provider = RecordingProvider()
    client = make_client(provider, FakeEmbeddingProvider())
    post_entry(client, response=RISKY)
    post_entry(client, response="I've been thinking about the lease again.")
    (prompt,) = provider.prompts
    assert EARLIER_HEADER not in prompt


def test_retrieval_k_of_zero_shows_no_earlier_entry(repo):
    provider = RecordingProvider()
    settings = Settings(_env_file=None, provider="fake", retrieval_k=0)
    client = guest_client(create_app(settings, provider, repo, FakeEmbeddingProvider()), repo)
    post_entry(client)
    post_entry(client, response=f"{ANSWER} Again.")
    assert EARLIER_HEADER not in provider.prompts[1]


def add_dated_entries(repo):
    for day in (0, 7, 14):
        repo.add(make_entry(created_at=NOW + timedelta(days=day)))


def test_map_is_empty_without_entries(client):
    reply = client.get("/map")
    assert reply.status_code == 200
    assert reply.json()["themes"] == []


def test_map_shows_a_theme_from_three_entries_over_two_weeks(client, repo):
    add_dated_entries(repo)
    (theme,) = client.get("/map").json()["themes"]
    assert (theme["id"], theme["label"], theme["count"]) == (
        "putting-off-task",
        "Putting things off",
        3,
    )
    add_guests(repo, "someone-else")
    assert client.get("/map", headers=bearer("someone-else")).json()["themes"] == []


def test_rename_a_theme(client, repo):
    add_dated_entries(repo)
    body = {"theme_id": "putting-off-task", "action": "rename", "label": "The lease call"}
    assert client.post("/map/actions", json=body).status_code == 201
    assert client.get("/map").json()["themes"][0]["label"] == "The lease call"


def test_a_stored_change_of_a_kind_that_is_gone_does_not_break_the_map(client, repo):
    add_dated_entries(repo)
    old = {"theme_id": "putting-off-task", "action": "merge", "into": "holding-back"}
    repo.add_action(ThemeAction(client_id="local", **old, payload={"into": "holding-back"}))
    assert client.get("/map").json()["themes"][0]["id"] == "putting-off-task"
    assert client.get("/me/export").json()["theme_actions"][0]["action"] == "merge"
    assert client.post("/map/actions", json=old).status_code == 422


def test_link_without_a_target_is_422(client):
    reply = client.post("/map/actions", json={"theme_id": "putting-off-task", "action": "unlink"})
    assert reply.status_code == 422
    assert "unlink needs into" in reply.json()["detail"]


@pytest.mark.parametrize(
    "body, problem",
    [
        ({"action": "link", "label": "helps with"}, "link needs into"),
        ({"action": "link", "into": "went-well"}, "link needs label"),
        ({"action": "link", "into": "putting-off-task", "label": "is"}, "linked to itself"),
        ({"action": "mark", "entry_ids": ["a"]}, "mark needs entry_ids and effect"),
    ],
)
def test_action_without_what_it_needs_is_422(client, body, problem):
    reply = client.post("/map/actions", json={"theme_id": "putting-off-task"} | body)
    assert reply.status_code == 422
    assert problem in reply.json()["detail"]


def test_mark_and_link_come_back_on_the_map(client, repo):
    add_dated_entries(repo)
    entry_id = client.get("/map").json()["moments"][0]["entry_id"]
    good_day = make_entry(created_at=NOW + timedelta(days=15))
    good_day.analysis.themes.append("went-well")
    good_day.analysis.theme_confidence.append(ThemeConfidence(theme="went-well", confidence="low"))
    repo.add(good_day)
    mark = {"action": "mark", "entry_ids": [entry_id], "effect": "hindered"}
    link = {"action": "link", "into": "went-well", "label": "gets in the way of"}
    for body in (mark, link):
        body["theme_id"] = "putting-off-task"
        assert client.post("/map/actions", json=body).status_code == 201
    reply = client.get("/map").json()
    assert reply["themes"][0]["marks"] == {entry_id: "hindered"}
    assert reply["links"][0]["label"] == "gets in the way of"


def test_only_the_database_check_fails_when_the_database_cannot_be_opened(settings, tmp_path):
    # a folder is not a file sqlite can open
    repo = SQLiteRepository(str(tmp_path))
    app = create_app(settings=settings, provider=StubProvider(), repo=repo)
    client = TestClient(app, raise_server_exceptions=False)
    assert client.get("/health").status_code == 200
    reply = client.get("/health/db")
    assert reply.status_code == 500
    assert reply.json()["error"] == "internal_error"


def test_browser_calls_are_allowed_from_the_listed_origins(repo):
    origins = "https://depthmap.example, http://localhost:5173"
    settings = Settings(_env_file=None, provider="fake", cors_origins=origins)
    client = TestClient(create_app(settings=settings, provider=StubProvider(), repo=repo))
    for origin in ("https://depthmap.example", "http://localhost:5173"):
        reply = client.get("/health", headers={"Origin": origin})
        assert reply.headers["access-control-allow-origin"] == origin
    other = client.get("/health", headers={"Origin": "https://elsewhere.example"})
    assert "access-control-allow-origin" not in other.headers
    preflight = client.options(
        "/entries",
        headers={
            "Origin": "https://depthmap.example",
            "Access-Control-Request-Method": "DELETE",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200


def test_feedback_is_stored_and_blank_feedback_is_422(client):
    reply = client.post("/feedback", json={"text": " The Map confused me. "})
    assert reply.status_code == 201
    assert reply.json()["text"] == "The Map confused me."
    assert client.post("/feedback", json={"text": "  "}).status_code == 422


@pytest.mark.parametrize("token", [None, ""])
def test_admin_stats_is_404_without_a_token_in_the_settings(repo, token):
    settings = Settings(_env_file=None, provider="fake", admin_token=token)
    client = TestClient(create_app(settings=settings, repo=repo))
    assert client.get("/admin/stats", headers={"Authorization": "Bearer "}).status_code == 404


def test_admin_stats_needs_the_token(repo):
    settings = Settings(_env_file=None, provider="fake", admin_token="test-token")
    client = guest_client(create_app(settings=settings, repo=repo), repo)
    post_entry(client)
    client.post("/feedback", json={"text": "The Map confused me."})

    assert client.get("/admin/stats").status_code == 401
    wrong = client.get("/admin/stats", headers={"Authorization": "Bearer nope"})
    assert wrong.status_code == 401
    reply = client.get("/admin/stats", headers={"Authorization": "Bearer test-token"})
    assert reply.status_code == 200
    body = reply.json()
    assert (body["sessions"], body["answers"], body["feedback"]) == (1, 1, 1)
    assert len(body["days"]) == 1
    assert "The Map confused me." not in reply.text


@pytest.mark.parametrize("path, field", [("/entries", "response"), ("/ask", "question")])
@pytest.mark.parametrize("status", [502, 429, 503, 401, 404, 413, 422, 500])
def test_every_error_has_the_crisis_lines(settings, repo, monkeypatch, path, field, status):
    if path == "/ask" and status == 404:
        pytest.skip("a question about earlier answers has no 404")
    if status == 503:
        monkeypatch.setattr("depthmap.api.MODEL_PLACES", 0)
    if status == 429:
        settings.rate_limit_client = 0
    provider = {502: StubProvider(fail=True), 500: CrashingProvider()}.get(status, StubProvider())
    client = guest_client(create_app(settings, provider, repo), repo)
    # without an earlier answer a question goes to no model
    earlier = make_entry()
    earlier.risk = assess(earlier.response, load_lexicon())
    earlier.provider = provider.name
    repo.add(earlier)
    text = {413: "a" * MAX_BODY_BYTES, 422: ""}.get(status, "What came of the call?")
    question_id = "gone" if status == 404 else "avoid-01"
    headers = {"Authorization": "Bearer expired"} if status == 401 else {}
    reply = client.post(path, json={"question_id": question_id, field: text}, headers=headers)
    assert reply.status_code == status
    assert set(reply.json()) == {"error", "detail", "emergency", "resources_intro", "resources"}


def test_an_answer_sent_again_is_stored_and_read_once(make_client):
    provider = StubProvider()
    client = make_client(provider)
    first = post_entry(client)
    calls = provider.calls
    again = post_entry(client)
    assert (again.status_code, again.json()) == (201, first.json())
    assert provider.calls == calls
    post_entry(client, response="Something else.")
    assert post_entry(client).json()["id"] != first.json()["id"]


def test_a_flagged_answer_sent_again_is_not_judged_again(settings, repo):
    settings.risk_classifier = True
    provider = FlaggingClassifier()
    client = guest_client(create_app(settings, provider, repo), repo)
    first = post_entry(client)
    calls = provider.calls
    assert post_entry(client).json() == first.json()
    assert first.json()["generated_by_model"] is False
    assert (provider.calls, len(repo.list())) == (calls, 1)


def test_an_answer_sent_again_before_its_reply_is_read_once(make_client):
    provider = WaitingProvider()
    client = make_client(provider)
    with ThreadPoolExecutor() as pool:
        first = pool.submit(post_entry, client)
        assert provider.asked.wait(10)
        assert post_entry(client).status_code == 503
        provider.may_answer.set()
    assert post_entry(client).json() == first.result().json()
    assert len(client.get("/entries").json()) == provider.calls == 1


def test_the_same_words_on_another_day_are_a_new_answer(make_client, monkeypatch):
    client = make_client(StubProvider())
    first = post_entry(client).json()["id"]
    monkeypatch.setattr("depthmap.routes.entries.SENT_AGAIN", timedelta(0))
    assert post_entry(client).json()["id"] != first


def test_an_id_that_cannot_be_stored_is_not_found(client):
    assert client.get("/entries/%00").status_code == 404


def test_replies_are_not_cached(client):
    assert client.get("/entries").headers["cache-control"] == "no-store"
