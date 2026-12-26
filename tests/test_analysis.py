import json
from datetime import UTC, datetime

import pytest
from conftest import StubProvider
from test_store import make_entry

from depthmap.analysis import AnalysisParseError, AnalysisValidationError, analyze
from depthmap.codebook import load_codebook
from depthmap.prompts.analysis import (
    ANALYSIS_PROMPT_VERSION,
    build_system_prompt,
    build_user_prompt,
)
from depthmap.providers import ProviderError, ProviderRefusal, Reply
from depthmap.validator import load_rules

QUESTION = "What did you put off this week?"
ANSWER = "I kept avoiding the call with my landlord about the lease."
CODEBOOK = load_codebook()
RULES = load_rules()


def fake_reply(**changes):
    reply = json.loads(StubProvider().complete_json("", f"Answer: {ANSWER}", None).text)
    return json.dumps(reply | changes)


class SecondTryProvider:
    name = "second-try"
    model = "second-try"

    def __init__(self):
        self.calls = 0

    def complete_json(self, system, user, schema):
        self.calls += 1
        self.user = user
        if self.calls == 1:
            return Reply("not json")
        return StubProvider().complete_json(system, user, schema)


class RecordingProvider(StubProvider):
    def complete_json(self, system, user, schema):
        self.user = user
        return super().complete_json(system, user, schema)


def test_a_nul_in_the_reply_is_dropped():
    raw = fake_reply(reflection="You wrote about a call\0 that was put off again this week.")
    analysis = analyze(QUESTION, ANSWER, StubProvider(raw=raw), CODEBOOK, RULES)
    assert analysis.reflection == "You wrote about a call that was put off again this week."


def test_analyze_returns_analysis():
    provider = StubProvider()
    analysis = analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert 1 <= len(analysis.themes) <= 4
    assert set(analysis.themes) <= set(CODEBOOK.active_ids())
    assert [item.theme for item in analysis.theme_confidence] == analysis.themes
    assert "no reflection on your answer" in analysis.reflection
    assert analysis.tone.labels == []
    assert analysis.follow_up_question.endswith("?")
    assert analysis.prompt_version == ANALYSIS_PROMPT_VERSION == "v2.4"
    assert analysis.codebook_version == CODEBOOK.version
    assert provider.calls == 1


def test_fake_output_is_deterministic():
    first = analyze(QUESTION, ANSWER, StubProvider(), CODEBOOK, RULES)
    assert first == analyze(QUESTION, ANSWER, StubProvider(), CODEBOOK, RULES)


def test_the_keyword_program_does_not_guess():
    # it used to pick a theme by the length of the answer when no word matched
    assert analyze(QUESTION, "Toast again.", StubProvider(), CODEBOOK, RULES).themes == []


def test_words_without_a_topic_pick_no_theme():
    answer = "I went back home from the gym after lunch and slept well."
    assert analyze(QUESTION, answer, StubProvider(), CODEBOOK, RULES).themes == []


def test_bad_json_retries_once_then_raises():
    provider = StubProvider(raw="not json")
    with pytest.raises(AnalysisParseError) as raised:
        analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert provider.calls == 2
    assert raised.value.raw == "not json"
    assert raised.value.problems[0].startswith("Invalid JSON")


def test_retry_succeeds_on_second_reply():
    provider = SecondTryProvider()
    analysis = analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert provider.calls == 2
    assert analysis.themes
    # told what was wrong, or a model that picks the likeliest words would send the same again
    assert provider.user.startswith("Your last reply could not be used: Invalid JSON")
    assert provider.user.endswith(ANSWER)


def test_a_rejected_wording_is_asked_again_with_the_answer():
    provider = RecordingProvider(violations="You should call them.")
    with pytest.raises(AnalysisValidationError):
        analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert provider.user.startswith("Your last reply was rejected.")
    assert provider.user.endswith(ANSWER)


def test_follow_up_without_question_mark_is_rejected():
    provider = StubProvider(raw=fake_reply(follow_up_question="Tell me more about the landlord."))
    with pytest.raises(AnalysisParseError) as raised:
        analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert "follow_up_question" in raised.value.problems[0]


def test_unknown_theme_id_is_rejected():
    reply = fake_reply(
        themes=["shadow-work"], theme_confidence=[{"theme": "shadow-work", "confidence": "high"}]
    )
    provider = StubProvider(raw=reply)
    with pytest.raises(AnalysisParseError) as raised:
        analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert raised.value.problems == ["themes: use only listed ids"]
    assert provider.calls == 2


def test_five_themes_are_rejected():
    five = CODEBOOK.active_ids()[:5]
    reply = fake_reply(
        themes=five, theme_confidence=[{"theme": theme, "confidence": "low"} for theme in five]
    )
    with pytest.raises(AnalysisParseError) as raised:
        analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES)
    assert raised.value.problems[0].startswith("themes:")


def test_confidence_for_another_theme_is_rejected():
    reply = fake_reply(theme_confidence=[{"theme": "went-well", "confidence": "low"}])
    with pytest.raises(AnalysisParseError) as raised:
        analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES)
    assert "theme_confidence" in raised.value.problems[0]


def test_a_feeling_named_by_the_model_is_dropped():
    reply = fake_reply(client_emotion="calm")
    analysis = analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES)
    assert analysis.client_emotion is None


def test_provider_error_propagates():
    provider = StubProvider(fail=True)
    with pytest.raises(ProviderError):
        analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert provider.calls == 1


def test_refusal_is_not_retried():
    provider = StubProvider(refuse=True)
    with pytest.raises(ProviderRefusal):
        analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert provider.calls == 1


def test_prompt_lists_every_code():
    prompt = build_system_prompt(CODEBOOK)
    for code in CODEBOOK.codes:
        assert f"{code.id}: {code.definition}" in prompt


def test_prompt_has_no_warmth_words():
    prompt = build_system_prompt(CODEBOOK).lower()
    for word in ("warm", "supportive", "empathetic", "compassionate"):
        assert word not in prompt


def earlier_entry(response, day):
    return make_entry(created_at=datetime(2026, 11, day, tzinfo=UTC)).model_copy(
        update={"response": response}
    )


def test_user_prompt_without_earlier_entries_is_unchanged():
    assert build_user_prompt(QUESTION, ANSWER) == f"Question: {QUESTION}\n\nAnswer: {ANSWER}"


def test_earlier_entries_are_listed_oldest_first_before_the_answer():
    newer = earlier_entry("I called the landlord and hung up.", 20)
    older = earlier_entry("The lease runs out soon.", 3)
    prompt = build_user_prompt(QUESTION, ANSWER, [newer, older])
    assert prompt.index("2026-11-03: The lease runs out soon.") < prompt.index(
        "2026-11-20: I called"
    )
    assert prompt.endswith(f"Answer: {ANSWER}")


def test_earlier_entries_reach_the_provider():
    provider = RecordingProvider()
    analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES, earlier=[earlier_entry("The lease.", 3)])
    assert "2026-11-03: The lease." in provider.user


def test_date_of_a_shown_entry_is_allowed_in_the_reply():
    reply = fake_reply(
        reflection="On 2026-11-03 you wrote about the lease, and now about the call."
    )
    shown = [earlier_entry("The lease runs out soon.", 3)]
    analysis = analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES, earlier=shown)
    assert "2026-11-03" in analysis.reflection


def test_date_in_a_follow_up_question_is_allowed_in_the_reply():
    reply = fake_reply(reflection="On 2026-11-03 you called the landlord, and nobody answered.")
    question = "What happened when you called on 2026-11-03?"
    analysis = analyze(question, "Nobody answered.", StubProvider(raw=reply), CODEBOOK, RULES)
    assert "2026-11-03" in analysis.reflection


def test_date_of_an_entry_that_was_not_shown_is_rejected():
    reply = fake_reply(
        reflection="On 2026-11-04 you wrote about the lease, and now about the call."
    )
    shown = [earlier_entry("The lease runs out soon.", 3)]
    with pytest.raises(AnalysisValidationError):
        analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES, earlier=shown)


def test_answer_that_fits_no_code_can_have_no_themes():
    provider = StubProvider(raw=fake_reply(themes=[], theme_confidence=[]))
    analysis = analyze(QUESTION, ANSWER, provider, CODEBOOK, RULES)
    assert analysis.themes == []
    assert provider.calls == 1


def test_prompt_allows_an_empty_theme_list():
    assert "themes: 0 to 4 ids" in build_system_prompt(CODEBOOK)


def test_prompt_allows_an_earlier_entry_only_when_listed():
    prompt = " ".join(build_system_prompt(CODEBOOK).split())
    assert "When earlier entries are listed before the question, you may mention one" in prompt
    assert "When none are listed, say nothing about earlier entries" in prompt


def test_earlier_entry_named_without_its_date_is_rejected():
    shown = [earlier_entry("The lease runs out soon.", 3)]
    for words in ("In your last entry you wrote about", "As you said before, this is about"):
        reply = fake_reply(reflection=f"{words} the lease, and now about the call.")
        with pytest.raises(AnalysisValidationError):
            analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES, earlier=shown)


def test_a_quote_that_is_not_in_the_answer_is_dropped():
    reply = fake_reply(change_talk="i kept  avoiding the call", sustain_talk="I like it this way.")
    analysis = analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES)
    assert (analysis.change_talk, analysis.sustain_talk) == ("i kept  avoiding the call", None)
    assert analysis.reflection


def test_an_episode_that_breaks_the_wording_rules_is_dropped():
    episode = {"wish": "To be heard.", "response_of_other": "He hung up."}
    for mine, kept in (("You should call them today.", False), ("I went quiet.", True)):
        reply = fake_reply(relational_episode=episode | {"response_of_self": mine})
        analysis = analyze(QUESTION, ANSWER, StubProvider(raw=reply), CODEBOOK, RULES)
        assert (analysis.relational_episode is not None) == kept
