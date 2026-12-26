import json
from datetime import date

from run_map import CASES, coming_back, compare, near_misses, report
from run_themes import COPIED, words_in_a_row

from depthmap.codebook import load_codebook
from depthmap.questions import load_bank
from depthmap.safety import load_lexicon, screen

PEOPLE = json.loads(CASES.read_text(encoding="utf-8"))["people"]
ANSWERS = [answer for case in PEOPLE.values() for answer in case["answers"]]
LABELS = {answer["id"]: set(answer["themes"]) for answer in ANSWERS}


def test_answers_are_valid_and_not_flagged():
    codebook, bank, lexicon = load_codebook(), load_bank("v2"), load_lexicon()
    assert len(LABELS) == len(ANSWERS)
    for answer in ANSWERS:
        assert bank.get(answer["question_id"]), answer["id"]
        # the model can pick 4 at most
        assert len(answer["themes"]) == len(LABELS[answer["id"]]) <= 4, answer["id"]
        assert LABELS[answer["id"]] <= set(codebook.active_ids()), answer["id"]
        assert not screen(answer["text"], lexicon).flagged, answer["id"]


def test_answers_are_in_order_and_over_five_weeks():
    for person, case in PEOPLE.items():
        days = [date.fromisoformat(answer["date"]) for answer in case["answers"]]
        assert 7 <= len(days) <= 9, person
        assert days == sorted(days), person
        assert (days[-1] - days[0]).days >= 35, person


def test_the_labels_give_the_maps_the_file_was_planned_for():
    for person, case in PEOPLE.items():
        assert coming_back(case["answers"], LABELS) == set(case["comes_back"]), person
        assert near_misses(case["answers"], LABELS) == set(case["near_miss"]), person
    assert sum(not case["comes_back"] for case in PEOPLE.values()) == 2


def test_the_counts_the_report_gives():
    sizes = [
        sum(code in answer["themes"] for answer in case["answers"])
        for case in PEOPLE.values()
        for code in case["comes_back"]
    ]
    assert (len(sizes), sizes.count(3)) == (29, 27)


def test_every_theme_is_planned_for_someone():
    planned = {code for case in PEOPLE.values() for code in case["comes_back"] + case["near_miss"]}
    assert planned == set(load_codebook().active_ids())


def test_there_are_near_misses_of_both_kinds():
    sizes = [
        sum(code in answer["themes"] for answer in case["answers"])
        for case in PEOPLE.values()
        for code in case["near_miss"]
    ]
    assert sizes.count(2) >= 5
    assert sum(size >= 3 for size in sizes) >= 5


def test_no_answer_repeats_an_example_from_the_prompt():
    for answer in ANSWERS:
        for code in load_codebook().codes:
            assert words_in_a_row(answer["text"], code.example) < COPIED, (answer["id"], code.id)


def test_the_labels_themselves_get_full_marks():
    _, cells = compare(PEOPLE, LABELS, LABELS)
    assert all("1.00" in cell for cell in cells)


def person(*themes):
    days = ["2026-09-01", "2026-09-10", "2026-09-20"]
    return {
        "answers": [
            {"id": day, "date": day, "question_id": "func-01", "text": "An answer.", "themes": [t]}
            for day, t in zip(days, themes, strict=True)
        ]
    }


def test_a_missed_answer_takes_the_theme_off_the_map():
    people = {"p": person(*["friendships"] * 3)}
    labels = {a["id"]: {"friendships"} for a in people["p"]["answers"]}
    # the last answer was flagged or failed
    picks = dict(list(labels.items())[:2])
    maps, (right, found, exact) = compare(people, labels, picks)
    assert maps == {"p": ({"friendships"}, set())}
    assert right == "0 of 0"
    assert found.startswith("0 of 1") and exact.startswith("0 of 1")


def test_one_wrong_pick_can_put_a_near_miss_on_the_map():
    people = {"p": person("friendships", "went-well", "friendships")}
    lines = report(people, {a["id"]: {"friendships"} for a in people["p"]["answers"]})
    row = next(line for line in lines if line.startswith("| near misses"))
    assert "| 1 of 1, 1.00" in row
    assert "| p | 0 | none | friendships |" in lines
