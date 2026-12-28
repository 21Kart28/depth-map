import json

import pytest
import real_run
import run_map
import run_replies
import run_safety
import run_themes
from rate_replies import replies_in
from real_run import RESULTS

from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.prompts import analysis
from depthmap.providers import FakeProvider, ProviderRefusal, get_provider
from depthmap.safety import classifier


def test_run_without_a_key_stops(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="ANTHROPIC_API_KEY"):
        real_run.real_settings()


def test_saved_file_says_what_was_run(monkeypatch, tmp_path):
    monkeypatch.setattr(real_run, "RESULTS", tmp_path)
    path = real_run.save("themes", "test-model", "analysis v0", "the table")
    text = path.read_text(encoding="utf-8")
    assert path.name.startswith("themes-test-model-20")
    assert "- model: test-model\n- prompts: analysis v0\n" in text
    assert "- commit: " in text
    assert text.endswith("\nthe table\n")


def test_a_model_name_can_have_a_colon_or_a_slash(monkeypatch, tmp_path):
    monkeypatch.setattr(real_run, "RESULTS", tmp_path)
    assert "org-qwen3-4b" in real_run.save("ask", "org/qwen3:4b", "ask v0", "the table").name


def test_the_label_changes_with_the_text_around_the_answer(monkeypatch):
    before = real_run.prompt_label("ask")
    monkeypatch.setattr(real_run, "build_ask_prompt", lambda question, entries: question)
    assert real_run.prompt_label("ask") != before


class Model:
    """Answers like the keyword program, and says each reply cost a tenth of a dollar."""

    name = "anthropic"
    model = "claude-haiku-5-5"

    def __init__(self):
        self.calls = 0

    def complete_json(self, system, user, schema):
        self.calls += 1
        return FakeProvider().complete_json(system, user, schema)._replace(output_tokens=200_000)


@pytest.fixture
def model(monkeypatch, tmp_path):
    model = Model()
    monkeypatch.setattr(real_run, "get_provider", lambda settings: model)
    monkeypatch.setattr(real_run, "SPENT", tmp_path / "spent.txt")
    monkeypatch.setattr(real_run, "RESULTS", tmp_path / "results")
    monkeypatch.setenv("DEPTHMAP_PROVIDER", "anthropic")
    monkeypatch.setenv("EVAL_MAX_DOLLARS", "0.3")
    return model


def test_themes_stop_at_the_cap_and_save_nothing(model, monkeypatch):
    monkeypatch.setattr("sys.argv", ["run_themes.py", "--real"])
    with pytest.raises(SystemExit, match=r"dollar cap: \$0.3000 spent, cap \$0.30"):
        run_themes.main()
    assert model.calls == 3
    assert not real_run.RESULTS.exists()


def test_a_run_without_the_examples_has_its_own_file_name(model, monkeypatch):
    monkeypatch.setenv("EVAL_MAX_DOLLARS", "20")
    monkeypatch.setattr("sys.argv", ["run_themes.py", "--real", "--no-examples"])
    run_themes.main()
    [path] = real_run.RESULTS.iterdir()
    assert path.name.startswith("no-examples-claude-haiku")
    assert "taken out of the prompt" in path.read_text(encoding="utf-8")


def test_a_set_invite_code_still_scores_the_model(model, monkeypatch):
    monkeypatch.setenv("DEPTHMAP_INVITE_CODE", "a-code")
    monkeypatch.setattr("sys.argv", ["run_themes.py", "--real"])
    with pytest.raises(SystemExit, match="dollar cap"):
        run_themes.main()
    assert model.calls == 3


def test_the_next_eval_starts_from_what_the_last_one_spent(model, monkeypatch):
    real_run.SPENT.write_text("0.25\n")
    monkeypatch.setattr("sys.argv", ["run_safety.py", "--classifier"])
    with pytest.raises(real_run.CapReached, match="stopped at the dollar cap"):
        run_safety.main()
    # the 8 that were on their way when the cap was reached
    assert model.calls <= 8
    assert not real_run.RESULTS.exists()


def test_a_new_wording_of_the_danger_check_is_scored_before_the_app_has_it(model, monkeypatch):
    monkeypatch.setattr(classifier, "RISK_PROMPT", "the old wording")
    monkeypatch.setattr(classifier, "RISK_PROMPT_VERSION", "v1")
    monkeypatch.setenv("EVAL_RISK_PROMPT", "the new wording\r\n")
    monkeypatch.setenv("EVAL_MAX_DOLLARS", "20")
    systems = set()
    complete = model.complete_json

    def remember(system, user, schema):
        systems.add(system)
        return complete(system, user, schema)

    monkeypatch.setattr(model, "complete_json", remember)
    monkeypatch.setattr(run_safety, "diary", lambda: [])
    monkeypatch.setattr("sys.argv", ["run_safety.py", "--classifier", "--practice"])
    run_safety.main()
    assert systems == {"the new wording"}
    [path] = real_run.RESULTS.iterdir()
    assert path.name.startswith("practice-safety-claude-haiku")
    assert "prompts: risk check v2 " in path.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("script", "arguments"),
    [(run_themes, ["--real"]), (run_replies, []), (run_map, ["--real"])],
    ids=["themes", "replies", "map"],
)
def test_a_new_wording_of_the_analysis_is_scored_with_the_list_of_themes(
    model, monkeypatch, script, arguments
):
    monkeypatch.setattr(analysis, "SYSTEM_PROMPT", "the old wording")
    monkeypatch.setattr(analysis, "ANALYSIS_PROMPT_VERSION", "v2.4")
    monkeypatch.setenv("EVAL_ANALYSIS_PROMPT", "the new wording\r\n")
    monkeypatch.setenv("EVAL_MAX_DOLLARS", "20")
    monkeypatch.setenv("DEPTHMAP_RISK_CLASSIFIER", "false")
    # one person is enough to see what is sent
    people = json.loads(run_map.CASES.read_text(encoding="utf-8"))["people"]
    first = dict(list(people.items())[:1])
    monkeypatch.setattr(run_map, "CASES", real_run.SPENT.with_name("people.json"))
    run_map.CASES.write_text(json.dumps({"people": first}), encoding="utf-8")
    systems = set()
    complete = model.complete_json

    def remember(system, user, schema):
        systems.add(system)
        return complete(system, user, schema)._replace(output_tokens=0)

    monkeypatch.setattr(model, "complete_json", remember)
    monkeypatch.setattr("sys.argv", ["", *arguments])
    script.main()
    [system] = systems
    assert system.startswith("the new wording\n")
    assert all(f"{code}: " in system for code in load_codebook().active_ids())
    [path] = real_run.RESULTS.glob("*.md")
    assert "prompts: analysis v2.5 " in path.read_text(encoding="utf-8")


def test_the_replies_are_to_answers_nobody_has_read():
    read = set()
    for sheet in RESULTS.glob("new-replies-*-2026-12-25-*.csv"):
        read |= {answer for _, answer, _, _ in replies_in(sheet)}
    fresh = [text for _, text in run_replies.answers()]
    assert len(set(fresh)) == 28
    assert len(read) == 28
    assert not any(one in other or other in one for one in fresh for other in read)


def test_only_an_eval_sends_a_failed_call_again():
    settings = Settings(_env_file=None, provider="anthropic", anthropic_api_key="not-a-key")
    assert get_provider(settings).max_retries == 0
    assert real_run.real_provider(settings).max_retries == 5


def test_a_refused_call_counts_towards_the_cap(model, monkeypatch):
    def refuse(system, user, schema):
        raise ProviderRefusal(0, 600_000)

    monkeypatch.setattr(model, "complete_json", refuse)
    capped = real_run.real_provider(None)
    with pytest.raises(ProviderRefusal):
        capped.complete_json("", "", None)
    with pytest.raises(real_run.CapReached):
        capped.complete_json("", "", None)


@pytest.mark.parametrize("cap", ["0", "-1", "nan", "200"])
def test_a_cap_that_would_not_hold_is_refused(model, monkeypatch, cap):
    monkeypatch.setenv("EVAL_MAX_DOLLARS", cap)
    with pytest.raises(SystemExit, match="at most 20"):
        real_run.real_provider(None)


def test_no_cap_without_a_price(model, monkeypatch):
    monkeypatch.setattr(model, "model", "some-new-model", raising=False)
    with pytest.raises(SystemExit, match="no price for some-new-model"):
        real_run.real_provider(None)
