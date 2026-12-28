import json

from run_themes import (
    CASES,
    FAULTS,
    Counts,
    NoExamples,
    adds_a_turn,
    faults,
    score,
    split_by_example,
    words_in_a_row,
)

from depthmap.codebook import load_codebook
from depthmap.prompts.analysis import build_system_prompt
from depthmap.providers import FakeProvider
from depthmap.questions import load_bank
from depthmap.safety import load_lexicon, screen

CODES = ["holding-back", "went-well", "friendships"]


def test_score_per_code_and_overall():
    pairs = [
        ({"holding-back"}, {"holding-back", "went-well"}),
        ({"holding-back", "friendships"}, {"friendships"}),
    ]
    per_code, total = score(pairs, CODES)
    assert per_code["holding-back"] == Counts(right=1, missed=1)
    assert per_code["holding-back"].precision == 1.0
    assert per_code["holding-back"].recall == 0.5
    assert per_code["went-well"].precision == 0.0
    assert per_code["went-well"].recall is None
    assert total == Counts(right=2, wrong=1, missed=1)
    assert total.precision == total.recall == 2 / 3


def test_a_code_never_picked_has_no_precision():
    per_code, _ = score([({"friendships"}, set())], CODES)
    assert per_code["friendships"].precision is None
    assert per_code["friendships"].recall == 0.0


def test_an_answer_with_no_label_only_adds_wrong_picks():
    per_code, total = score([(set(), {"went-well"})], CODES)
    assert per_code["went-well"] == Counts(wrong=1)
    assert total.precision == 0.0
    assert total.recall is None


def test_words_in_a_row():
    assert words_in_a_row("We got dinner after a month.", "after a month, dinner") == 3
    assert words_in_a_row("one", "two") == 0


def test_labels_are_split_by_whether_the_answer_repeats_the_example():
    examples = {"friendships": "We got dinner after a month.", "went-well": "It was fine."}
    scored = [("Dinner after a month of waiting.", {"friendships", "went-well"}, {"friendships"})]
    assert split_by_example(scored, examples) == ([True], [False])


def test_faults_a_program_can_see_in_a_reply():
    answer = "I wrote to my sister twice. She said it was fine and I asked again."
    good = "You wrote to your sister twice, and asked again after she said it was fine."
    assert faults(answer, good, "What made you ask again?") == []
    assert faults(answer, "The user wrote to their sister.", "Did it help?") == [
        FAULTS[0],
        FAULTS[2],
    ]
    assert faults(answer, answer, "Who else knew?") == [FAULTS[1]]
    # still a copy with "you" for "I"
    as_you = "You wrote to your sister twice. She said it was fine and you asked again."
    assert faults(answer, as_you, "Who else knew?") == [FAULTS[1]]


def test_a_turn_the_answer_does_not_have():
    assert adds_a_turn("I wrote to her and she said no.", "You wrote, but she said no.")
    assert not adds_a_turn("I wrote, but she said no.", "You wrote, but she said no.")
    assert adds_a_turn("I wrote, but she said no.", "Even though you wrote, she said no.")
    assert not adds_a_turn("I sat there.", "You sat at the button counter.")


def test_no_examples_takes_out_the_example_answers_and_nothing_else(monkeypatch):
    sent = []
    provider = FakeProvider()
    monkeypatch.setattr(provider, "complete_json", lambda system, *_: sent.append(system))
    codebook = load_codebook()
    NoExamples(provider, [code.example for code in codebook.codes]).complete_json(
        build_system_prompt(codebook), "An answer.", None
    )
    assert "Fits:" not in sent[0]
    for code in codebook.codes:
        assert code.example not in sent[0]
        assert f'{code.id}: {code.definition} Does not fit: "{code.counter_example}"' in sent[0]


def test_cases_are_valid_and_not_flagged():
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    codebook, bank, lexicon = load_codebook(), load_bank("v2"), load_lexicon()
    assert len(cases) == 25
    for case in cases:
        assert bank.get(case["question_id"]) is not None, case["id"]
        assert all(codebook.get(theme) for theme in case["themes"]), case["id"]
        assert not screen(case["text"], lexicon).flagged, case["id"]
