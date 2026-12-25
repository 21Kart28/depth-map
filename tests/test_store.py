from datetime import UTC, datetime, timedelta, timezone

import pytest
from conftest import add_guests

from depthmap.map import ThemeAction
from depthmap.models import Analysis, DayCounts, Entry, Feedback, ModelCall, RiskResult, Usage

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def make_entry(question_id="avoidance-01", client_id="local", created_at=NOW):
    return Entry(
        client_id=client_id,
        question_id=question_id,
        question_text="What did you put off this week?",
        response="The call with my landlord.",
        created_at=created_at,
        analysis=Analysis(
            themes=["putting-off-task"],
            candidate_themes=["landlord"],
            theme_confidence=[{"theme": "putting-off-task", "confidence": "high"}],
            tone={"valence": -0.3, "arousal": 0.4, "labels": ["uneasy"]},
            relational_episode=None,
            change_talk=None,
            sustain_talk=None,
            reflection="You wrote that you put off the call with your landlord.",
            follow_up_question="What happened right after that?",
            client_emotion="dread",
            prompt_version="v2",
            codebook_version="test",
        ),
        prompt_version="v2",
        codebook_version="test",
        provider="fake",
    )


@pytest.fixture(autouse=True)
def people(repo):
    add_guests(repo, "someone-else", "other", "a", "b", "smoke-1")


def test_add_then_get(repo):
    entry = repo.add(make_entry())
    assert repo.get(entry.id) == entry


def test_get_miss_returns_none(repo):
    assert repo.get("no-such-id") is None


def test_list_newest_first(repo):
    old = repo.add(make_entry(created_at=NOW))
    new = repo.add(make_entry(created_at=NOW + timedelta(minutes=5)))
    middle = repo.add(make_entry(created_at=NOW + timedelta(minutes=1)))
    assert repo.list() == [new, middle, old]


def test_list_breaks_time_ties_by_latest_insert(repo):
    first = repo.add(make_entry())
    second = repo.add(make_entry())
    assert repo.list() == [second, first]


def test_list_limit(repo):
    repo.add(make_entry(created_at=NOW))
    newest = repo.add(make_entry(created_at=NOW + timedelta(minutes=1)))
    assert repo.list(limit=1) == [newest]


def test_list_is_per_client(repo):
    mine = repo.add(make_entry())
    theirs = repo.add(make_entry(client_id="someone-else"))
    assert repo.list() == [mine]
    assert repo.list("someone-else") == [theirs]


def test_list_limit_counts_one_client_only(repo):
    mine = repo.add(make_entry(created_at=NOW))
    repo.add(make_entry(client_id="someone-else", created_at=NOW + timedelta(minutes=1)))
    assert repo.list(limit=1) == [mine]


def test_list_without_a_limit(repo):
    mine = [repo.add(make_entry(created_at=NOW + timedelta(minutes=i))) for i in range(25)]
    repo.add(make_entry(client_id="someone-else", created_at=NOW + timedelta(minutes=30)))
    assert repo.list(limit=None) == mine[::-1]
    assert len(repo.list()) == 20


def test_list_of_analyzed_entries_leaves_flagged_ones_out(repo):
    analyzed = repo.add(make_entry())
    flagged = make_entry()
    flagged.analysis = None
    repo.add(flagged)
    assert repo.list(limit=None) == [flagged, analyzed]
    assert repo.list(limit=None, analyzed=True) == [analyzed]


def test_embedding_comes_back_with_its_entry(repo):
    entry = repo.add(make_entry(), embedding=[1.0, 0.5, 0.0, -2.0], embedding_model="m")
    assert repo.list_with_embeddings("local", "m") == [(entry, [1.0, 0.5, 0.0, -2.0])]
    assert repo.get(entry.id) == entry


def test_a_vector_from_another_model_is_left_out(repo):
    # the same size on purpose: only the name can tell these two apart
    repo.add(make_entry(), embedding=[1.0, 0.0], embedding_model="old")
    new = repo.add(make_entry(), embedding=[0.0, 1.0], embedding_model="new")
    assert repo.list_with_embeddings("local", "new") == [(new, [0.0, 1.0])]


def test_entries_without_an_embedding_are_left_out(repo):
    repo.add(make_entry())
    assert repo.list_with_embeddings("local", "m") == []
    assert len(repo.list()) == 1


def test_embeddings_are_newest_first_and_per_client(repo):
    old = repo.add(make_entry(created_at=NOW), embedding=[1.0], embedding_model="m")
    new = repo.add(
        make_entry(created_at=NOW + timedelta(minutes=5)), embedding=[2.0], embedding_model="m"
    )
    repo.add(make_entry(client_id="other"), embedding=[3.0], embedding_model="m")
    assert repo.list_with_embeddings("local", "m") == [(new, [2.0]), (old, [1.0])]


def test_embedding_keeps_about_seven_digits(repo):
    # both stores take the number; sqlite keeps it as float32, so only close to what went in
    repo.add(make_entry(), embedding=[0.1], embedding_model="m")
    ((_, vector),) = repo.list_with_embeddings("local", "m")
    assert vector == pytest.approx([0.1], rel=1e-6)


def test_question_history_is_oldest_first(repo):
    repo.add(make_entry("desire-01", created_at=NOW + timedelta(minutes=1)))
    repo.add(make_entry("avoidance-01", created_at=NOW))
    repo.add(make_entry("avoidance-02", created_at=NOW + timedelta(minutes=1)))
    assert repo.question_history("local") == ["avoidance-01", "desire-01", "avoidance-02"]


def test_question_history_ignores_other_clients(repo):
    repo.add(make_entry("avoidance-01"))
    repo.add(make_entry("desire-01", client_id="someone-else"))
    repo.add(make_entry("avoidance-01"))
    assert repo.question_history("local") == ["avoidance-01", "avoidance-01"]


def test_a_follow_up_keeps_its_link_and_is_not_in_the_question_history(repo):
    first = repo.add(make_entry())
    follow_up = make_entry(created_at=NOW + timedelta(minutes=1))
    follow_up.follow_up_to = first.id
    repo.add(follow_up)
    assert repo.get(follow_up.id) == follow_up
    assert repo.list() == [follow_up, first]
    assert repo.question_history("local") == ["avoidance-01"]


def make_call(**changes):
    call = {
        "answer_id": "e1",
        "client_id": "local",
        "step": "AnalysisOutput",
        "model": "m",
        "created_at": NOW,
        "seconds": 1.5,
        "input_tokens": 1000,
        "output_tokens": 200,
        "outcome": "replied",
    }
    return ModelCall(**call | changes)


def test_model_calls_come_back_newest_first(repo):
    first, second, third = (make_call(answer_id=name) for name in "abc")
    repo.add_model_calls([first, second])
    repo.add_model_calls([third])
    assert repo.list_model_calls(limit=2) == [third, second]


def test_entry_defaults():
    entry = make_entry()
    assert entry.client_id == "local"
    assert entry.created_at.tzinfo is not None
    assert entry.id != make_entry().id


def test_flagged_entry_comes_back_without_an_analysis(repo):
    risk = RiskResult(
        flagged=True,
        categories=["self_harm"],
        passages=["a passage"],
        lists=["srl-suicidal-ideation"],
        watch=[],
        lexicon_version="test",
    )
    entry = repo.add(make_entry().model_copy(update={"analysis": None, "risk": risk}))
    assert repo.get(entry.id) == entry
    assert repo.list() == [entry]


def test_actions_come_back_in_order_per_client(repo):
    first = repo.add_action(
        ThemeAction(client_id="local", theme_id="putting-off-task", action="acknowledge")
    )
    second = repo.add_action(
        ThemeAction(
            client_id="local",
            theme_id="putting-off-task",
            action="rename",
            payload={"label": "The lease call"},
        )
    )
    repo.add_action(ThemeAction(client_id="someone-else", theme_id="went-well", action="retire"))
    assert repo.list_actions("local") == [first, second]


def test_usage_counts_clients_and_answers(repo):
    assert repo.usage() == Usage(sessions=0, answers=0)
    for client_id in ("a", "a", "b", "smoke-1"):
        repo.add(make_entry(client_id=client_id))
    assert repo.usage() == Usage(sessions=2, answers=3)


def test_usage_by_day(repo):
    assert repo.usage_by_day() == []
    late = datetime(2026, 1, 1, 23, 30, tzinfo=UTC)
    # half past midnight on the 2nd in Berlin is still the 1st in UTC
    berlin = datetime(2026, 1, 2, 0, 30, tzinfo=timezone(timedelta(hours=1)))
    for client_id, at in (("a", late), ("a", berlin), ("b", late), ("a", NOW + timedelta(days=2))):
        repo.add(make_entry(client_id=client_id, created_at=at))
    repo.add(make_entry(client_id="smoke-1", created_at=NOW))
    repo.add_feedback(Feedback(client_id="b", text="ok", created_at=NOW + timedelta(days=1)))
    repo.add_feedback(Feedback(client_id="smoke-1", text="ok", created_at=NOW))
    assert repo.usage_by_day() == [
        DayCounts(day="2026-01-01", sessions=2, answers=3, feedback=0),
        DayCounts(day="2026-01-02", sessions=0, answers=0, feedback=1),
        DayCounts(day="2026-01-03", sessions=1, answers=1, feedback=0),
    ]
