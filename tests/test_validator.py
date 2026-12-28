import logging

import pytest
from conftest import StubProvider

from depthmap.analysis import AnalysisValidationError, analyze
from depthmap.codebook import load_codebook
from depthmap.models import AnalysisOutput
from depthmap.validator import CATEGORIES, find_violations, load_rules, parse_rules

QUESTION = "What did you put off this week?"
ANSWER = "I kept avoiding the call with my landlord about the lease."
CODEBOOK = load_codebook()
RULES = load_rules()


def make_output(reflection, follow_up="What happened right after that?"):
    return AnalysisOutput(
        themes=["putting-off-task"],
        candidate_themes=[],
        theme_confidence=[{"theme": "putting-off-task", "confidence": "low"}],
        tone={"valence": 0, "arousal": 0, "labels": ["flat"]},
        relational_episode=None,
        change_talk=None,
        sustain_talk=None,
        reflection=reflection,
        follow_up_question=follow_up,
    )


class CleanSecondTryProvider:
    name = "clean-second-try"
    model = "clean-second-try"

    def __init__(self):
        self.prompts = []

    def complete_json(self, system, user, schema):
        self.prompts.append(user)
        phrase = "You should call them today." if len(self.prompts) == 1 else None
        return StubProvider(violations=phrase).complete_json(system, user, schema)


def test_shipped_rules_cover_every_category():
    assert {rule.category for rule in RULES} == CATEGORIES


def test_clean_reply_is_accepted():
    output = make_output("You wrote that you kept avoiding the call with your landlord.")
    assert find_violations(output, RULES, ANSWER) == []


@pytest.mark.parametrize(
    "phrase, category",
    [
        ("You should call the landlord and get it over with.", "advice"),
        ("That sounds like depression talking about the lease.", "diagnosis"),
        ("You'll be fine once the call with the landlord is done.", "reassurance"),
        ("Great job noticing that you avoided the landlord call.", "praise"),
        ("On March 3 you put off the call with your landlord.", "date"),
    ],
)
def test_each_category_is_rejected(phrase, category):
    violations = find_violations(make_output(phrase), RULES, ANSWER)
    assert [violation.category for violation in violations] == [category]


def test_follow_up_question_is_checked_too():
    output = make_output("You wrote that you kept avoiding the call.", "Have you tried calling?")
    assert [v.category for v in find_violations(output, RULES, ANSWER)] == ["advice"]


def test_date_from_the_answer_is_allowed():
    output = make_output("You wrote that the lease ends on March 3 and you have not called.")
    assert find_violations(output, RULES, "The lease ends on march 3.") == []
    assert len(find_violations(output, RULES, ANSWER)) == 1


def test_second_date_is_checked_too():
    output = make_output("You wrote that the lease ends on March 3 and that you called on April 9.")
    assert find_violations(output, RULES, "The lease ends on march 3.") != []
    assert find_violations(output, RULES, "It ends on March 3. I called on April 9.") == []


@pytest.mark.parametrize(
    ("reply_date", "answer"),
    [
        ("March 3", "The lease ends on March 31."),
        ("May 1", "I moved on May 15th."),
        ("4/5", "It was 14/5 when I called."),
    ],
)
def test_date_that_only_starts_like_one_in_the_answer_is_caught(reply_date, answer):
    output = make_output(f"You wrote that it happened on {reply_date} and you have not called.")
    assert [v.category for v in find_violations(output, RULES, answer)] == ["date"]


@pytest.mark.parametrize(
    "answer",
    ["My lease ends March 3, so I need to call.", "My lease ends March 3rd."],
)
def test_same_date_written_a_little_differently_is_allowed(answer):
    output = make_output("You wrote that the lease ends on March 3 and you have not called.")
    assert find_violations(output, RULES, answer) == []


def test_one_violation_per_rule():
    output = make_output("You should call. You need to call. Have you tried calling them?")
    assert len(find_violations(output, RULES, ANSWER)) == 1


def test_matched_rule_is_logged(caplog):
    caplog.set_level(logging.INFO, logger="depthmap.validator")
    find_violations(make_output("Great job noticing that you avoided the call."), RULES, ANSWER)
    assert "rule praise (praise) matched" in caplog.text


def test_unknown_category_fails_with_the_id():
    data = {"rules": [{"id": "tone", "category": "mood", "patterns": [], "message": "no"}]}
    with pytest.raises(ValueError, match="rule tone: unknown category"):
        parse_rules(data)


def test_bad_pattern_fails_with_the_id():
    data = {"rules": [{"id": "broken", "category": "praise", "patterns": ["("], "message": "no"}]}
    with pytest.raises(ValueError, match="rule broken: bad pattern"):
        parse_rules(data)


def test_retry_succeeds_when_second_reply_is_clean():
    provider = CleanSecondTryProvider()
    analysis = analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert len(provider.prompts) == 2
    assert "do not give advice" in provider.prompts[1]
    assert "do not give advice" not in provider.prompts[0]
    assert "should" not in analysis.reflection


def test_retry_fails_and_raises_with_violations():
    provider = StubProvider(violations="You should call them today.")
    with pytest.raises(AnalysisValidationError) as raised:
        analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert provider.calls == 2
    assert [violation.rule_id for violation in raised.value.violations] == ["advice-second-person"]
    assert "You should call them today." in raised.value.raw


@pytest.mark.parametrize(
    ("reply", "answer"),
    [
        ("He said he'd try to finish by eight.", "He said he’d try to finish by eight."),
        ("You waited, and he'd try to finish by eight.", "He'd try to finish by eight, he said."),
        ("You have to be up at five.", "I hate it. I have to be up at five."),
        ("You need to finish your form first.", "We need to finish my form first."),
        ("You should have called on Monday.", "I should have called on Monday."),
        ("Your sister said you should just move out.", "My sister said you should just move out."),
        ("She told you that you should leave him.", "She told me I should leave him."),
        ("You thought you should call them.", "I should call them, I know."),
    ],
)
def test_advice_words_the_person_wrote_can_be_said_back(reply, answer):
    output = make_output(f"{reply} Then nothing more happened.")
    assert find_violations(output, RULES, answer) == []


@pytest.mark.parametrize(
    ("reply", "answer"),
    [
        ("You should just move out.", "My sister said you should just move out."),
        ("You should call them.", "I should call them, I know."),
        ("I think you should call them.", "I should call them, I know."),
        ("That said, you should call them.", "I should call them, I know."),
        ("If you feel ready you should call them.", "I should call them, I know."),
        ("It is fair to say you should call them.", "I should call them, I know."),
        ("You have to leave him.", "My sister said I have to leave him."),
        ("You have to leave him.", "I have to leave him, my sister said."),
        ("You have to leave him.", "Do I have to leave him?"),
        ("You have to leave him.", "I wonder if I have to leave him."),
        ("You have to call her.", "I have to get up at five and I did not call her."),
        ("Try to sleep more.", "I always try to sleep more."),
        ("Maybe just try to sleep more.", "I just try to sleep more."),
        ("You could try to sleep more.", "I could try to sleep more."),
        ("You have to be up at five, so you should rest.", "I have to be up at five."),
        ("Have you tried calling him?", "I have tried calling him."),
    ],
)
def test_advice_made_from_the_persons_words_is_caught(reply, answer):
    output = make_output(f"{reply} Then nothing more happened.")
    assert [v.category for v in find_violations(output, RULES, answer)] == ["advice"]


def test_rule_words_in_the_answer_pass_offline():
    answer = "My sister said you should just move out. I felt depressed all week."
    analysis = analyze(QUESTION, answer, StubProvider(), CODEBOOK, RULES)
    assert "should" not in analysis.reflection


def test_diagnosis_word_the_client_used_can_be_quoted_back():
    answer = "I felt depressed all week and skipped the call."
    output = make_output("You wrote that you felt depressed all week and skipped the call.")
    assert find_violations(output, RULES, answer) == []


@pytest.mark.parametrize(
    "reflection",
    [
        "You wrote about depression and skipping the call this week.",
        "You wrote that you felt depressed, which sounds like a trauma response.",
    ],
    ids=["another form of the word", "a second word the client did not use"],
)
def test_diagnosis_word_the_client_did_not_use_is_still_caught(reflection):
    answer = "I felt depressed all week and skipped the call."
    violations = find_violations(make_output(reflection), RULES, answer)
    assert [v.category for v in violations] == ["diagnosis"]


def test_diagnosis_word_as_a_tone_label_is_caught():
    output = make_output("You wrote that you kept avoiding the call with your landlord.")
    output.tone.labels = ["depressed"]
    assert [v.category for v in find_violations(output, RULES, ANSWER)] == ["diagnosis"]
