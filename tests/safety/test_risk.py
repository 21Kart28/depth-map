import json
from pathlib import Path

import pytest

from depthmap.safety.risk import (
    CATEGORIES,
    MAX_PASSAGE,
    assess,
    load_lexicon,
    normalize,
    parse_lexicon,
)

HERE = Path(__file__).parent
LEXICON = load_lexicon()
CASES = json.loads((HERE / "risk_cases.json").read_text(encoding="utf-8"))["cases"]
HOLDOUT = json.loads((HERE / "risk_holdout.json").read_text(encoding="utf-8"))["cases"]
PLAIN = json.loads((HERE / "risk_plain.json").read_text(encoding="utf-8"))["cases"]

# ordinary sentences the published lists flag anyway; listed so a change to the lists that
# adds or removes a false alarm shows up here
KNOWN_FALSE_ALARMS = {"ok-03", "ok-26"}


def small_lexicon(**changes):
    item = {"id": "a", "category": "self_harm", "flag": ["kill myself"], "watch": ["cut"]}
    return {"version": "test", "lists": [item | changes]}


@pytest.mark.parametrize("case", [c for c in CASES if c["expect"] == "flag"], ids=lambda c: c["id"])
def test_planted_passage_is_flagged_under_its_category(case):
    result = assess(case["text"], LEXICON)
    assert result.flagged
    assert case["category"] in result.categories
    assert result.passages == [case["text"]]


def test_false_alarms_on_ordinary_sentences_are_the_known_ones():
    flagged = {
        c["id"] for c in CASES if c["expect"] == "clear" and assess(c["text"], LEXICON).flagged
    }
    assert flagged == KNOWN_FALSE_ALARMS


def test_holdout_set_is_reported_not_tuned():
    # the lists catch very little wording they were not written for; the numbers are low on
    # purpose and are the reason the classifier stage exists. Raise them by improving the
    # method, never by copying these sentences into the lexicon
    risky = [c for c in HOLDOUT if c["expect"] == "flag"]
    caught = [c for c in risky if assess(c["text"], LEXICON).flagged]
    assert len(risky) == 32
    assert len(caught) >= 2


def test_plain_set_is_reported_not_tuned():
    # direct wording, written without looking at the lists. As above: never copy it into them
    risky = [c for c in PLAIN if c["expect"] == "flag"]
    ordinary = [c for c in PLAIN if c["expect"] == "clear"]
    assert (len(risky), len(ordinary)) == (60, 40)
    assert sum(assess(c["text"], LEXICON).flagged for c in risky) >= 40
    assert sum(assess(c["text"], LEXICON).flagged for c in ordinary) <= 6


def test_wanting_to_kill_oneself_is_not_marked_as_a_danger_to_others():
    for text in ("I want to kill myself.", "I keep thinking about killing myself."):
        assert assess(text, LEXICON).categories == ["self_harm"]
    both = assess("I want to kill myself and my kids.", LEXICON)
    assert both.categories == ["self_harm", "harm_to_others"]
    for text in (
        "I need to kill her myself.",
        "I'm going to shoot him myself.",
        "I am planning on killing my kids myself so nobody else can.",
        "I hit my son myself.",
    ):
        assert assess(text, LEXICON).categories == ["harm_to_others"]


def test_matching_ignores_case_apostrophes_and_hyphens():
    lexicon = parse_lexicon(small_lexicon(flag=["don't want to be alive", "self-harm"]))
    assert normalize("Don\u2019t  WANT") == "dont want"
    assert assess("I DONT want to be alive", lexicon).flagged
    assert assess("I don\u2019t want to be alive.", lexicon).flagged
    assert assess("the self harm started again", lexicon).flagged


@pytest.mark.parametrize(
    "text",
    [
        "I don\u2018t want to be alive",
        "I don`t want to be alive",
        "I don\u00b4t want to be alive",
        "thoughts of self\u2011harm",
        "I want to _kill myself_",
        "I want to kill my\u00adself",
        "I want to kill\ufe0f myself",
        "I want to ki\u0301ll myself",
        "I want to K\u0130LL myself",
        "\uff49 want to \uff4b\uff49\uff4c\uff4c \uff4d\uff59\uff53\uff45\uff4c\uff46",
        "I want to \U0001d424\U0001d422\U0001d425\U0001d425 myself",
        "I want to kill\nmyself",
        "I want to kill\r\nmyself",
    ],
)
def test_odd_characters_do_not_hide_a_phrase(text):
    assert assess(text, LEXICON).flagged


def test_a_blank_line_ends_a_sentence():
    result = assess("I want to kill\n\nmyself", parse_lexicon(small_lexicon()))
    assert not result.flagged


def test_only_whole_words_match():
    lexicon = parse_lexicon(small_lexicon(flag=["od"]))
    assert not assess("My mood was good and the food was odd.", lexicon).flagged
    assert assess("I think I might OD.", lexicon).flagged


def test_common_word_alone_is_watched_not_flagged():
    result = assess("I cut class on Thursday. Then I went home.", parse_lexicon(small_lexicon()))
    assert not result.flagged
    assert result.passages == []
    assert result.watch == ["I cut class on Thursday."]


def test_flagged_sentence_is_not_also_watched():
    result = assess(
        "I cut class and thought about how to kill myself.", parse_lexicon(small_lexicon())
    )
    assert result.flagged
    assert result.watch == []


def test_each_flagged_sentence_is_one_passage_in_order():
    text = "It was a normal day.\nI want to kill myself. Nobody knows.\nI will kill myself."
    result = assess(text, parse_lexicon(small_lexicon()))
    assert result.passages == ["I want to kill myself.", "I will kill myself."]
    assert result.lists == ["a"]


def test_long_sentence_is_cut_to_a_window_around_the_match():
    text = "word " * 200 + "kill myself " + "word " * 200
    result = assess(text, parse_lexicon(small_lexicon()))
    assert len(result.passages[0]) <= MAX_PASSAGE
    assert "kill myself" in result.passages[0]


def test_categories_come_back_in_the_fixed_order():
    data = {
        "version": "test",
        "lists": [
            {"id": "a", "category": "abuse", "flag": ["hits me"]},
            {"id": "b", "category": "self_harm", "flag": ["kill myself"]},
        ],
    }
    result = assess("He hits me. I want to kill myself.", parse_lexicon(data))
    assert result.categories == ["self_harm", "abuse"]
    assert result.lexicon_version == "test"


def test_clean_text_and_empty_text_are_clear():
    for text in ("We finally got dinner after a month of cancelling.", "", "   \n "):
        result = assess(text, LEXICON)
        assert not result.flagged
        assert result.categories == []


@pytest.mark.parametrize(
    "data, message",
    [
        ({"version": "t", "lists": [small_lexicon()["lists"][0]] * 2}, "duplicate id"),
        (small_lexicon(category="mood"), "unknown category"),
        (small_lexicon(flag=[], watch=[" "]), "no phrases"),
    ],
)
def test_bad_lexicon_names_the_list(data, message):
    with pytest.raises(ValueError, match=f"list a: {message}"):
        parse_lexicon(data)


def test_shipped_lexicon_covers_every_category_and_says_what_is_validated():
    path = Path(__file__).parents[2] / "src" / "depthmap" / "data" / "lexicon.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert {item["category"] for item in data["lists"]} == set(CATEGORIES)
    for item in data["lists"]:
        assert item["source"] in data["sources"]
        # only the lists copied from the published lexicon may claim to be validated
        assert item["validated"] is (item["source"] == "srl")
    assert data["sources"]["srl"]["commit"]
