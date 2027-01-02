from datetime import timedelta

import pytest
from test_map import BANK, CODEBOOK, START, follow_up, link, make_action, make_entry

from depthmap.map import compute
from depthmap.sharing import (
    choices,
    may_share,
    shared_actions,
    shared_entries,
    shared_map,
    themes_on,
)

SHARED = {"holding-back", "naming-a-need", "went-well"}
UNSHARED = "putting-off-task"
UNSHARED_LABEL = "Putting off task"
SECRET = "zanzibar"
NOW = START + timedelta(days=40)


def answers():
    """Three shared answers, three with a shared and an unshared theme, one fully unshared."""
    return [
        *(make_entry(f"s{n}", day, ["holding-back"]) for n, day in enumerate((0, 7, 14))),
        *(
            make_entry(f"m{n}", day, ["holding-back", UNSHARED], response=f"{SECRET} {n}")
            for n, day in enumerate((1, 8, 15))
        ),
        make_entry("u0", 3, [UNSHARED], response=f"only {SECRET}"),
    ]


def build(entries, actions=(), themes=SHARED):
    return shared_map(entries, list(actions), set(themes), CODEBOOK, BANK, now=NOW)


def shared_ids(entries, actions=(), themes=SHARED):
    return [entry.id for entry in shared_entries(entries, list(actions), set(themes))]


def test_an_answer_with_an_unshared_theme_is_nowhere_on_the_map():
    entries = [*answers(), make_entry("said-it", 10, ["naming-a-need", UNSHARED])]
    own = next(t for t in compute(entries, [], CODEBOOK, BANK).themes if t.id == "holding-back")
    # the person's own Map has all of it, so the checks below are not empty
    assert (own.count, own.co_occurring[0].id) == (6, UNSHARED)
    assert own.contradicting_entry_ids == ["said-it"]

    result = build(entries)
    assert [moment.entry_id for moment in result.moments] == ["s0", "s1", "s2"]
    (theme,) = result.themes
    assert (theme.id, theme.count, theme.unprompted_count) == ("holding-back", 3, 3)
    assert theme.entry_ids == ["s0", "s1", "s2"]
    assert [passage.entry_id for passage in theme.passages] == ["s0", "s1", "s2"]
    assert theme.co_occurring == []
    assert theme.contradicting_entry_ids == []
    assert result.emerging == []


def test_the_unshared_theme_and_its_name_are_nowhere_in_the_reply():
    renamed = make_action(UNSHARED, "rename", 2, label="The landlord thing")
    for actions in ([], [renamed]):
        text = build(answers(), actions).model_dump_json()
        assert "holding-back" in text
        for hidden in (UNSHARED, UNSHARED_LABEL, "The landlord thing"):
            assert hidden not in text


def test_a_word_only_unshared_answers_have_is_nowhere_in_the_reply():
    assert SECRET in compute(answers(), [], CODEBOOK, BANK).model_dump_json()
    assert SECRET not in build(answers()).model_dump_json()


def test_a_follow_up_to_an_unshared_answer_is_not_shared():
    chain = [
        make_entry("first", 0, [UNSHARED]),
        follow_up("second", 0.01, ["holding-back"], "first"),
        follow_up("third", 0.02, ["went-well"], "second"),
    ]
    assert shared_ids(chain) == []
    # the same two answers are shared once the first one is
    assert shared_ids(chain, themes=SHARED | {UNSHARED}) == ["first", "second", "third"]
    assert build(chain).moments == []


def test_a_follow_up_to_an_answer_that_is_gone_is_not_shared():
    assert shared_ids([follow_up("second", 1, ["holding-back"], "deleted")]) == []


def test_a_flagged_answer_is_not_shared_and_changes_no_number():
    flagged = make_entry("flagged", 5, ["holding-back"], response=SECRET)
    flagged = flagged.model_copy(update={"analysis": None})
    after_it = follow_up("after", 6, ["holding-back"], "flagged")
    assert shared_ids([*answers(), flagged, after_it]) == ["s0", "s1", "s2"]
    assert build([*answers(), flagged, after_it]) == build(answers())


def test_an_answer_without_a_theme_is_not_shared():
    assert shared_ids([make_entry("bare", 0, [])]) == []


def test_a_theme_added_by_hand_keeps_an_answer_back():
    added = make_action(UNSHARED, "add", 20, label="x", entry_ids=["s0"])
    assert themes_on(answers(), [added])["s0"] == {"holding-back", UNSHARED}
    assert shared_ids(answers(), [added]) == ["s1", "s2"]
    own = make_action("mentions-brother", "add", 20, label="Mentions his brother", entry_ids=["s1"])
    text = build(answers(), [added, own]).model_dump_json()
    assert shared_ids(answers(), [added, own]) == ["s2"]
    assert "brother" not in text


def test_a_retired_theme_still_keeps_its_answers_back():
    retired = make_action(UNSHARED, "retire", 20)
    assert shared_ids(answers(), [retired]) == ["s0", "s1", "s2"]
    assert SECRET not in build(answers(), [retired]).model_dump_json()


def test_changes_to_unshared_themes_and_answers_do_not_come_through():
    actions = [
        make_action(UNSHARED, "rename", 20, label="hidden name"),
        make_action(UNSHARED, "mark", 21, entry_ids=["s0"], effect="helped"),
        make_action("holding-back", "mark", 22, entry_ids=["m0", "s1"], effect="hindered"),
        make_action("holding-back", "mark", 23, entry_ids=["m1"], effect="both"),
        link("holding-back", UNSHARED, 24, "hidden link"),
        link(UNSHARED, "holding-back", 25, "hidden link back"),
        make_action("holding-back", "rename", 26, label="Swallowing it"),
        make_action("holding-back", "merge", 27, into="went-well"),
    ]
    kept = shared_actions(actions, SHARED, {"s0", "s1", "s2"})
    assert [(action.action, action.payload) for action in kept] == [
        ("mark", {"entry_ids": ["s1"], "effect": "hindered"}),
        ("rename", {"label": "Swallowing it"}),
    ]
    result = build(answers(), actions)
    assert (result.themes[0].label, result.themes[0].marks) == ("Swallowing it", {"s1": "hindered"})
    assert result.links == []
    assert "hidden" not in result.model_dump_json()


def test_a_link_between_two_shared_themes_comes_through_and_can_be_removed():
    entries = [*answers(), make_entry("good", 2, ["went-well"])]
    drawn = link("holding-back", "went-well", 20, "gets in the way of")
    assert [(each.source, each.target) for each in build(entries, [drawn]).links] == [
        ("holding-back", "went-well")
    ]
    removed = make_action("holding-back", "unlink", 21, into="went-well")
    assert build(entries, [drawn, removed]).links == []


def test_a_retired_shared_theme_is_off_the_therapists_map_too():
    retired = make_action("holding-back", "retire", 20)
    result = build(answers(), [retired])
    assert result.themes == []
    assert len(result.moments) == 3
    back = make_action("holding-back", "add", 21)
    assert [theme.id for theme in build(answers(), [retired, back]).themes] == ["holding-back"]


def test_a_theme_added_to_unshared_answers_looks_as_if_it_never_was():
    entries = [make_entry("a", 0, ["holding-back"]), make_entry("b", 2, ["holding-back", UNSHARED])]
    added = make_action("holding-back", "add", 20, label="hidden name", entry_ids=["b", "u0"])
    result = build(entries, [added])
    assert result == build(entries)
    assert (result.themes, [theme.source for theme in result.emerging]) == ([], ["codebook"])
    assert shared_actions([added], SHARED, {"a"}) == []
    # one with a shared answer left comes through without the others
    (kept,) = shared_actions([added], SHARED, {"a", "b"})
    assert kept.payload["entry_ids"] == ["b"]


def test_candidates_are_never_shared():
    entries = [make_entry("a", 0, ["holding-back"], candidates=["money worries"])]
    assert compute(entries, [], CODEBOOK, BANK).candidates
    assert build(entries).candidates == []


def test_a_share_of_nothing_the_person_has_shows_nothing():
    result = build(answers(), themes={"went-well"})
    assert (result.themes, result.emerging, result.moments, result.links) == ([], [], [], [])


def test_choices_are_the_themes_on_the_answers_with_their_names():
    actions = [
        make_action("holding-back", "rename", 20, label="Swallowing it"),
        make_action("mentions-brother", "add", 21, label="Mentions his brother", entry_ids=["s0"]),
        make_action("went-well", "add", 22, entry_ids=["not-theirs"]),
    ]
    found = choices(answers(), actions, CODEBOOK)
    assert [(choice.id, choice.label, choice.answers) for choice in found] == [
        ("holding-back", "Swallowing it", 6),
        (UNSHARED, UNSHARED_LABEL, 4),
        ("mentions-brother", "Mentions his brother", 1),
    ]


@pytest.mark.parametrize(
    "patient_made_up, therapist_made_up, sharing, allowed",
    [
        (True, True, False, True),
        (True, True, True, True),
        (False, False, True, True),
        (False, False, False, False),
        (True, False, True, False),
        (False, True, True, False),
        (True, False, False, False),
        (False, True, False, False),
    ],
)
def test_who_may_share_with_whom(patient_made_up, therapist_made_up, sharing, allowed):
    assert may_share(patient_made_up, therapist_made_up, sharing) is allowed
