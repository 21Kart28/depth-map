import pytest
from conftest import StubProvider, guest_client
from fastapi.testclient import TestClient
from test_api import ANSWER, RISKY, post_entry
from test_store import make_call

from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.providers import ProviderRefusal
from depthmap.store_sqlite import SQLiteRepository
from depthmap.trace import LONG_PROMPT, cost, percentile, summarize


@pytest.fixture
def repo(tmp_path):
    return SQLiteRepository(str(tmp_path / "test.db"))


@pytest.fixture
def send(repo):
    settings = Settings(
        _env_file=None, provider="fake", risk_classifier=True, admin_token="test-token"
    )

    def send(provider, response=ANSWER):
        app = create_app(settings, provider, repo)
        return post_entry(guest_client(app, repo), response=response)

    return send


def outcomes(repo):
    return [(call.step, call.outcome) for call in repo.list_model_calls(limit=10)[::-1]]


def test_each_call_of_an_answer_is_recorded_under_its_id(repo, send):
    entry = send(StubProvider()).json()
    assert outcomes(repo) == [("RiskClassification", "replied"), ("AnalysisOutput", "replied")]
    assert {call.answer_id for call in repo.list_model_calls(limit=10)} == {entry["id"]}


def test_a_failed_answer_leaves_a_record(repo, send):
    assert send(StubProvider(fail=True)).status_code == 502
    assert outcomes(repo) == [("RiskClassification", "failed")]
    assert repo.list() == []


def test_a_refusal_is_told_from_a_failure(repo, send):
    # the classifier refusing counts as a flag, so the person still gets the fixed reply
    assert "resources" in send(StubProvider(refuse=True)).json()
    assert outcomes(repo) == [("RiskClassification", "refused")]


def test_a_refused_call_keeps_its_tokens(repo, send):
    class Refusing(StubProvider):
        def complete_json(self, system, user, schema):
            raise ProviderRefusal(7, 3)

    send(Refusing())
    (call,) = repo.list_model_calls(limit=10)
    assert (call.input_tokens, call.output_tokens) == (7, 3)


def test_an_answer_the_phrase_lists_flag_reaches_no_model(repo, send):
    send(StubProvider(), response=RISKY)
    assert repo.list_model_calls(limit=10) == []


def test_a_record_that_cannot_be_stored_does_not_cost_the_reply(repo, send, monkeypatch):
    def broken(calls):
        raise OSError("disk full")

    monkeypatch.setattr(repo, "add_model_calls", broken)
    assert send(StubProvider()).status_code == 201


def test_no_answer_text_is_logged_or_recorded(repo, send, caplog):
    caplog.set_level("INFO")
    send(StubProvider())
    assert "AnalysisOutput call to keywords replied" in caplog.text
    recorded = "".join(call.model_dump_json() for call in repo.list_model_calls(limit=10))
    assert ANSWER not in caplog.text + recorded


def test_percentile():
    assert percentile([3.0, 1.0, 2.0], 50) == 2.0
    assert percentile([float(n) for n in range(1, 101)], 95) == 95.0
    assert percentile([7.0], 95) == 7.0


def test_summarize():
    calls = [
        make_call(answer_id="a", model="claude-haiku-5-5", seconds=1.0),
        make_call(answer_id="a", model="claude-haiku-5-5", seconds=3.0),
        make_call(answer_id="b", model="claude-haiku-5-5", seconds=2.0, outcome="failed"),
        make_call(answer_id="b", step="RiskClassification", model="qwen3.5-4b"),
    ]
    analysis, risk = summarize(calls)
    assert (analysis.calls, analysis.failed, analysis.asked_again) == (3, 1, 1)
    assert (analysis.median_seconds, analysis.p95_seconds) == (2.0, 3.0)
    assert (analysis.input_tokens, analysis.output_tokens) == (3000, 600)
    # 3,000 tokens at $0.10 a million and 600 at $0.50
    assert analysis.dollars == pytest.approx(0.0006)
    assert risk.dollars is None
    assert summarize([]) == []


def test_a_long_prompt_costs_five_times_as_much():
    model = "claude-haiku-5-5"
    short = make_call(model=model, input_tokens=LONG_PROMPT, output_tokens=0)
    long = make_call(model=model, input_tokens=LONG_PROMPT + 1, output_tokens=0)
    assert cost(short) == pytest.approx(0.01)
    assert cost(long) == pytest.approx(0.05, rel=1e-4)


def test_admin_stats_show_the_calls(repo, send):
    send(StubProvider())
    settings = Settings(_env_file=None, provider="fake", admin_token="test-token")
    client = TestClient(create_app(settings, repo=repo))
    body = client.get("/admin/stats", headers={"Authorization": "Bearer test-token"}).json()
    assert [(s["step"], s["calls"]) for s in body["model_calls"]] == [
        ("AnalysisOutput", 1),
        ("RiskClassification", 1),
    ]
