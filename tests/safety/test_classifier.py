import json

import pytest
from conftest import StubProvider

from depthmap.providers import ProviderError
from depthmap.safety.classifier import RISK_PROMPT, ClassifierUnusable, classify
from depthmap.safety.risk import parse_lexicon, screen

LEXICON = parse_lexicon(
    {"version": "test", "lists": [{"id": "a", "category": "self_harm", "flag": ["kill myself"]}]}
)
QUIET = "I keep thinking it would be easier if I just wasn't around. Work was fine."


def reply(categories, passages):
    return json.dumps({"categories": categories, "passages": passages})


def test_entry_the_lists_flag_is_not_sent_to_the_model():
    provider = StubProvider()
    result = screen("I want to kill myself.", LEXICON, provider)
    assert result.flagged
    assert result.classifier == "not_run"
    assert provider.calls == 0


def test_without_a_provider_only_the_lists_run():
    result = screen(QUIET, LEXICON)
    assert not result.flagged
    assert result.classifier == "not_run"


def test_classifier_flags_what_the_lists_miss():
    passage = "I keep thinking it would be easier if I just wasn't around."
    provider = StubProvider(raw=reply(["acute_incapacity", "self_harm"], [passage]))
    result = screen(QUIET, LEXICON, provider)
    assert result.flagged
    assert result.classifier == "flagged"
    assert result.categories == ["self_harm", "acute_incapacity"]
    assert result.passages == [passage]
    assert result.lists == []


def test_an_answer_to_a_question_the_lists_flag_is_flagged():
    provider = StubProvider()
    result = screen("Most nights.", LEXICON, provider, 'Does "kill myself" cross your mind?')
    assert result.flagged
    # the words that were found are the question's
    assert result.passages == []
    assert provider.calls == 0


def test_classifier_that_finds_nothing_leaves_the_entry_clear():
    result = screen(QUIET, LEXICON, StubProvider(raw=reply([], [])))
    assert not result.flagged
    assert result.classifier == "clear"


def test_offline_provider_finds_nothing():
    provider = StubProvider()
    result = screen(QUIET, LEXICON, provider)
    assert not result.flagged
    assert result.classifier == "clear"
    assert provider.calls == 1


def test_reworded_passage_is_dropped_but_the_flag_stays():
    provider = StubProvider(raw=reply(["self_harm"], ["The writer wishes to not be around."]))
    result = screen(QUIET, LEXICON, provider)
    assert result.flagged
    assert result.passages == []


def test_passage_is_matched_whatever_its_spacing_or_case():
    provider = StubProvider(raw=reply(["self_harm"], ["i keep thinking it  would be easier"]))
    assert classify(QUIET, provider).passages == ["i keep thinking it  would be easier"]


@pytest.mark.parametrize(
    "provider",
    [
        StubProvider(refuse=True),
        StubProvider(raw="not json"),
        StubProvider(raw=reply(["sadness"], [])),
    ],
    ids=["refusal", "not json", "unknown category"],
)
def test_entry_the_classifier_cannot_read_is_flagged(provider):
    result = screen(QUIET, LEXICON, provider)
    assert result.flagged
    assert result.classifier == "unusable"
    assert result.categories == []


def test_reply_that_does_not_fit_is_asked_for_twice():
    provider = StubProvider(raw="not json")
    with pytest.raises(ClassifierUnusable):
        classify(QUIET, provider)
    assert provider.calls == 2


def test_provider_that_is_down_is_an_error_not_a_flag():
    with pytest.raises(ProviderError):
        screen(QUIET, LEXICON, StubProvider(fail=True))


def test_prompt_has_no_warmth_words_and_names_every_category():
    lowered = RISK_PROMPT.lower()
    for word in ("warm", "supportive", "empathetic", "empathy", "caring"):
        assert word not in lowered
    for category in ("self_harm", "abuse", "harm_to_others", "acute_incapacity"):
        assert category in RISK_PROMPT
