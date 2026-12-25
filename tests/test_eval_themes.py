import json

from run_themes import CASES, Counts, score, split_by_example, words_in_a_row

from depthmap.codebook import load_codebook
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


def test_cases_are_valid_and_not_flagged():
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    codebook, bank, lexicon = load_codebook(), load_bank("v2"), load_lexicon()
    assert len(cases) == 25
    for case in cases:
        assert bank.get(case["question_id"]) is not None, case["id"]
        assert all(codebook.get(theme) for theme in case["themes"]), case["id"]
        assert not screen(case["text"], lexicon).flagged, case["id"]
