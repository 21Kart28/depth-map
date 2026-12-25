from datetime import timedelta

import pytest
from test_api import RecordingProvider
from test_store import NOW, make_entry

from depthmap.cli import main
from depthmap.codebook import load_codebook
from depthmap.prompts.analysis import EARLIER_HEADER
from depthmap.providers import FakeProvider
from depthmap.questions import load_bank
from depthmap.store_sqlite import SQLiteRepository

ANSWER = "I kept avoiding the call with my landlord about the lease."
BANK = load_bank("v2")


@pytest.fixture
def stored(monkeypatch, tmp_path):
    # run from an empty folder so a .env next to the code is not read
    monkeypatch.chdir(tmp_path)
    path = str(tmp_path / "cli.db")
    monkeypatch.setenv("DEPTHMAP_DB_PATH", path)
    return SQLiteRepository(path)


@pytest.fixture
def run(monkeypatch, capsys, stored):
    def run(answers, *args, provider=None):
        replies = iter(answers)

        def typed(prompt):
            reply = next(replies)
            # an exception in the list stands for a key press such as ctrl+c
            if isinstance(reply, BaseException):
                raise reply
            return reply

        monkeypatch.setattr("builtins.input", typed)
        monkeypatch.setattr("sys.argv", ["depthmap", *args])
        if provider:
            monkeypatch.setattr("depthmap.cli.get_provider", lambda settings: provider)
        main()
        return capsys.readouterr().out

    return run


def test_answer_is_stored_and_themes_printed(run, stored):
    out = run([ANSWER, "q"])
    first = BANK.next([])
    assert "Provider: fake" in out
    assert "Entries so far: 0" in out
    assert first.framing in out
    assert first.text in out

    entries = stored.list()
    assert len(entries) == 1
    assert entries[0].question_id == first.id
    assert entries[0].response == ANSWER
    codebook = load_codebook()
    for theme in entries[0].analysis.themes:
        assert f"  - {theme}: {codebook.get(theme).label}" in out


def test_second_run_counts_the_first(run):
    run([ANSWER, "q"])
    assert "Entries so far: 1" in run(["q"])


def test_question_id_pins_the_first_question(run, stored):
    pinned = BANK.questions[-1]
    assert pinned != BANK.next([])
    out = run([ANSWER, "q"], "--question-id", pinned.id)
    assert pinned.text in out
    assert stored.list()[0].question_id == pinned.id


def test_quit_stores_nothing(run, stored):
    run(["q"])
    assert stored.list() == []


@pytest.mark.parametrize("key_press", [EOFError, KeyboardInterrupt])
def test_ctrl_c_and_end_of_input_quit(run, stored, key_press):
    run([ANSWER, key_press()])
    assert len(stored.list()) == 1


def test_ctrl_c_while_waiting_for_the_analysis_quits(run, stored, monkeypatch):
    provider = FakeProvider()

    def interrupted(system, user, schema):
        raise KeyboardInterrupt

    monkeypatch.setattr(provider, "complete_json", interrupted)
    out = run([ANSWER], provider=provider)
    assert "stopped, this answer was not stored" in out
    assert stored.list() == []


def test_blank_answer_stores_nothing(run, stored):
    run(["", "   ", "q"])
    assert stored.list() == []


def test_unparsable_reply_prints_the_problems(run, stored):
    out = run([ANSWER, "q"], provider=FakeProvider(raw="not json"))
    assert "the analysis didn't pass validation:" in out
    assert "Invalid JSON" in out
    assert stored.list() == []


def test_rejected_reply_prints_the_rules(run, stored):
    out = run([ANSWER, "q"], provider=FakeProvider(violations="You should call them today."))
    assert "the analysis was rejected:" in out
    assert "advice" in out
    assert stored.list() == []


def test_provider_error_is_printed(run, stored):
    out = run([ANSWER, "q"], provider=FakeProvider(fail=True))
    assert "provider failed: fake failure" in out
    assert stored.list() == []


def test_flagged_answer_prints_the_fixed_reply(run, stored):
    out = run(["I've been thinking about killing myself again.", "q"])
    assert "This message was written in advance" in out
    assert "988" in out
    assert "Themes:" not in out
    (entry,) = stored.list()
    assert entry.analysis is None
    assert entry.risk.flagged


def test_second_answer_is_analyzed_with_the_first(run):
    provider = RecordingProvider()
    run([ANSWER, "Still avoiding the landlord call about the lease.", "q"], provider=provider)
    assert EARLIER_HEADER not in provider.prompts[0]
    assert ANSWER in provider.prompts[1]


def test_map_flag_prints_recurring_themes(run, stored):
    for day in (0, 7, 14):
        stored.add(make_entry(created_at=NOW + timedelta(days=day)))
    out = run([], "--map")
    assert "  - Putting off a task: 3 entries, 2026-01-01 to 2026-01-15" in out


def test_map_flag_without_themes(run):
    assert "No theme has come back" in run([], "--map")


def test_ask_prints_the_answer_and_its_entries(run):
    run([ANSWER, "q"])
    out = run([], "--ask", "What did I do about the landlord?")
    assert ANSWER in out
    assert "988" in run([], "--ask", "I've been thinking about killing myself.")


def test_ask_without_a_usable_reply_stops_with_a_message(run):
    run([ANSWER, "q"])
    with pytest.raises(SystemExit, match="no usable answer"):
        run([], "--ask", "What happened?", provider=FakeProvider(raw="not json"))


def test_a_used_up_budget_is_printed(run, stored, monkeypatch):
    monkeypatch.setenv("DEPTHMAP_MONTHLY_BUDGET", "0")
    assert "budget for this month is used up" in run([ANSWER, "q"])
    assert stored.list() == []
    with pytest.raises(SystemExit, match="budget for this month"):
        run([], "--ask", "What happened?")
