import re

import pytest
from conftest import guest_client

from depthmap.api import create_app
from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.providers import FakeProvider
from depthmap.questions import DOMAINS, MODES, check_targets, load_bank, parse_questions_v2
from depthmap.store_sqlite import SQLiteRepository
from depthmap.validator import load_rules


def make_question(**changes):
    question = {
        "id": "avoid-01",
        "domain": "avoidance",
        "mode": "concrete",
        "framing": "Most weeks have one thing that keeps sliding.",
        "question": "What did you put off this week, and what did you do instead?",
        "clinician_gated": False,
        "schema_hooks": ["themes"],
    }
    return question | changes


def test_bank_loads_23_questions():
    questions = load_bank("v2").questions
    assert len(questions) == 23


def test_domains_and_modes_are_known():
    questions = load_bank("v2").questions
    assert {q.domain for q in questions} == DOMAINS
    assert {q.mode for q in questions} == MODES


def test_gated_flags_are_read():
    gated = [q.id for q in load_bank("v2").questions if q.clinician_gated]
    assert gated == ["thought-04"]


def test_every_question_has_a_hook():
    for question in load_bank("v2").questions:
        assert question.schema_hooks


def test_framing_and_text_are_read():
    question = load_bank("v2").get("rel-ep-01")
    assert question.framing.endswith(".")
    assert question.text.endswith("?")


def test_v2_is_the_default_bank():
    assert Settings(_env_file=None).question_bank == "v2"


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"domain": "dreams"}, "avoid-01: unknown domain"),
        ({"mode": "deep"}, "avoid-01: unknown mode"),
        ({"schema_hooks": ["mood_score"]}, "avoid-01: unknown schema hook"),
    ],
)
def test_bad_question_fails_with_the_id(changes, message):
    with pytest.raises(ValueError, match=message):
        parse_questions_v2({"questions": [make_question(**changes)]})


def test_duplicate_id_fails_with_the_id():
    with pytest.raises(ValueError, match="avoid-01: duplicate id"):
        parse_questions_v2({"questions": [make_question(), make_question()]})


def test_api_shows_framing_and_domain(client):
    question = client.get("/questions/rel-ep-01").json()
    assert question["domain"] == "relationship-episode"
    assert question["framing"]


def test_api_still_serves_the_v1_bank(tmp_path):
    settings = Settings(_env_file=None, provider="fake", question_bank="v1")
    repo = SQLiteRepository(str(tmp_path / "test.db"))
    client = guest_client(create_app(settings, FakeProvider(), repo), repo)
    assert len(client.get("/questions").json()) == 14
    first = client.get("/questions/next").json()
    created = client.post("/entries", json={"question_id": first["id"], "response": "We argued."})
    assert created.status_code == 201
    assert client.get("/questions/next").json()["id"] != first["id"]


def test_every_target_is_a_code_in_the_codebook():
    check_targets(load_bank("v2").questions, load_codebook().active_ids())


def test_target_that_is_not_a_code_fails_with_the_question_id():
    questions = parse_questions_v2({"questions": [make_question(targets=["shadow-work"])]})
    with pytest.raises(ValueError, match="question avoid-01: unknown target code 'shadow-work'"):
        check_targets(questions, load_codebook().active_ids())


def test_question_without_targets_has_none():
    assert parse_questions_v2({"questions": [make_question()]})[0].targets == []
    assert load_bank("v2").get("avoid-01").targets == ["putting-off-task"]


def test_framing_lines_make_no_claims_about_people_in_general():
    # a framing line names what the question is about; it does not tell the client what most
    # people do, which is the same normalizing the model's replies are checked for
    general = re.compile(r"\b(most people|everyone|everybody|we all|usually|always|never)\b", re.I)
    rules = [rule for rule in load_rules() if rule.category in {"reassurance", "praise", "advice"}]
    for question in load_bank("v2").questions:
        assert not general.search(question.framing), question.id
        assert not [r.id for r in rules if any(p.search(question.framing) for p in r.patterns)]


def test_targets_are_not_shown_by_the_api(client):
    for path in ("/questions", "/questions/next", "/questions/avoid-01"):
        assert "targets" not in client.get(path).text
