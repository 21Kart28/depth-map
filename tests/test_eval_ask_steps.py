import json
from datetime import timedelta

import pytest
from ask_steps import MAX_STEPS, ask_in_steps
from test_store import NOW, make_entry

from depthmap.ask import NoAnswer
from depthmap.providers import FakeProvider, Reply
from depthmap.validator import load_rules


class ScriptedProvider(FakeProvider):
    """Takes the steps it is given, one per call, and keeps the prompts it was sent."""

    def __init__(self, *steps):
        super().__init__()
        self.steps = list(steps)
        self.prompts, self.schemas = [], []

    def complete_json(self, system, user, schema):
        self.prompts.append(user)
        self.schemas.append(schema.__name__)
        step = self.steps.pop(0)
        return Reply(step if isinstance(step, str) else json.dumps(step))


def search_step(query):
    return {"action": "search", "query": query}


def answer_step(text, *entry_ids):
    return {"action": "answer", "answer": text, "entry_ids": list(entry_ids)}


ENTRIES = [
    make_entry(created_at=NOW + timedelta(days=day)).model_copy(
        update={"id": f"e{day}", "response": f"text of day {day}"}
    )
    for day in range(20)
]


def run(*steps, search=lambda query: ENTRIES[:2]):
    provider = ScriptedProvider(*steps)
    return provider, ask_in_steps("What happened?", ENTRIES, search, provider, load_rules())


def test_a_search_then_an_answer():
    asked = []

    def search(query):
        asked.append(query)
        return ENTRIES[len(asked) : len(asked) + 1]

    provider, output = run(search_step("landlord"), answer_step("The call.", "e2"), search=search)
    assert (output.answer, output.entry_ids) == ("The call.", ["e2"])
    assert asked == ["What happened?", "landlord"]
    assert "id e1, 2026-01-02: text of day 1" in provider.prompts[0]
    assert "id e2, 2026-01-03: text of day 2" in provider.prompts[1]


def test_days_shows_the_entries_of_those_days():
    step = {"action": "days", "first_day": "2026-01-02", "last_day": "2026-01-03"}
    provider, _ = run(step, answer_step("Two days.", "e1", "e2"), search=lambda query: [])
    assert "id e1," in provider.prompts[1] and "id e2," in provider.prompts[1]
    assert "id e0," not in provider.prompts[1] and "id e3," not in provider.prompts[1]


def test_days_shows_ten_entries_at_most():
    provider, _ = run({"action": "days"}, answer_step("Nothing."), search=lambda query: [])
    assert provider.prompts[1].count("text of day") == 10


def test_an_answer_naming_an_entry_it_never_saw_is_sent_back():
    provider, output = run(answer_step("Made up.", "e9"), answer_step("Real.", "e1"))
    assert output.answer == "Real."
    assert "name only entries from the list" in provider.prompts[1]


def test_the_wording_rules_of_the_app_apply():
    provider, output = run(answer_step("You should call.", "e1"), answer_step("Real.", "e1"))
    assert output.answer == "Real."
    assert "do not give advice" in provider.prompts[1]


def test_a_step_that_does_not_fit_costs_one_step():
    provider, _ = run("not json", answer_step("Nothing settles it."))
    assert "did not fit the format" in provider.prompts[1]


def test_the_last_step_can_only_be_an_answer():
    last = {"answer": "Nothing settles it.", "entry_ids": []}
    provider, output = run(*[search_step("x")] * (MAX_STEPS - 1), last)
    assert output.answer == "Nothing settles it."
    assert provider.schemas == ["Step"] * (MAX_STEPS - 1) + ["AskOutput"]
    assert provider.prompts[-1].endswith("Steps left after this one: 0")


def test_it_gives_up_when_the_last_answer_names_an_unknown_entry():
    last = {"answer": "Made up.", "entry_ids": ["e9"]}
    with pytest.raises(NoAnswer):
        run(*[search_step("x")] * (MAX_STEPS - 1), last)
