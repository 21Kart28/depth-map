from datetime import UTC, datetime, timedelta

import pytest

from depthmap.codebook import parse_codebook
from depthmap.map import PASSAGE_LENGTH, MapResponse, MapTheme, ThemeAction, compute
from depthmap.models import Analysis, Entry
from depthmap.questions import QuestionBankV2, parse_questions_v2

START = datetime(2026, 10, 1, tzinfo=UTC)


def make_code(code_id, **changes):
    code = {
        "id": code_id,
        "branch": "actions",
        "label": code_id.replace("-", " ").capitalize(),
        "definition": "d",
        "example": "e",
        "counter_example": "c",
    }
    return code | changes


CODEBOOK = parse_codebook(
    {
        "version": "test",
        "branches": [{"id": "actions", "label": "What I do", "covers": "What you did."}],
        "codes": [
            make_code("holding-back", contradicted_by=["naming-a-need"]),
            make_code("naming-a-need"),
            make_code("putting-off-task"),
            make_code("went-well"),
        ],
    }
)


def make_question(question_id, domain, targets):
    return {
        "id": question_id,
        "domain": domain,
        "mode": "concrete",
        "framing": "f",
        "question": "q?",
        "clinician_gated": False,
        "schema_hooks": ["themes"],
        "targets": targets,
    }


BANK = QuestionBankV2(
    parse_questions_v2(
        {
            "questions": [
                make_question("asks-holding-back", "relationship-episode", ["holding-back"]),
                make_question("open", "functioning", []),
            ]
        }
    )
)


def make_entry(entry_id, day, themes, question_id="open", candidates=(), response=None):
    analysis = Analysis(
        themes=themes,
        candidate_themes=list(candidates),
        theme_confidence=[{"theme": theme, "confidence": "med"} for theme in themes],
        tone={"valence": 0, "arousal": 0, "labels": []},
        relational_episode=None,
        change_talk=None,
        sustain_talk=None,
        reflection="A reflection long enough to pass the length check on this field.",
        follow_up_question="What happened next?",
        prompt_version="v2",
        codebook_version="test",
    )
    return Entry(
        id=entry_id,
        question_id=question_id,
        question_text="q?",
        response=response or f"answer {entry_id}",
        created_at=START + timedelta(days=day),
        analysis=analysis,
        prompt_version="v2",
        codebook_version="test",
        provider="fake",
    )


def make_action(theme_id, action, day, **payload):
    return ThemeAction(
        client_id="local",
        theme_id=theme_id,
        action=action,
        payload=payload,
        created_at=START + timedelta(days=day),
    )


def build(entries, actions=(), **options):
    return compute(entries, list(actions), CODEBOOK, BANK, **options)


def theme_ids(result):
    return [theme.id for theme in result.themes]


def three(theme="holding-back", days=(0, 7, 14)):
    return [make_entry(f"e{n}", day, [theme]) for n, day in enumerate(days)]


def test_three_entries_two_weeks_apart_make_a_theme():
    result = build(three())
    assert theme_ids(result) == ["holding-back"]
    theme = result.themes[0]
    assert theme.label == "Holding back"
    assert theme.source == "codebook"
    assert theme.count == 3
    assert theme.first_seen == START
    assert theme.last_seen == START + timedelta(days=14)
    assert theme.entry_ids == ["e0", "e1", "e2"]
    assert [(p.entry_id, p.text) for p in theme.passages] == [
        ("e0", "answer e0"),
        ("e1", "answer e1"),
        ("e2", "answer e2"),
    ]


@pytest.mark.parametrize(
    "days, why",
    [((0, 7, 13), "thirteen days is short of the span"), ((0, 30), "two entries are too few")],
)
def test_below_either_threshold_is_not_a_theme(days, why):
    assert build(three(days=days)).themes == []


def test_thresholds_can_be_changed():
    assert theme_ids(build(three(days=(0, 3)), min_entries=2, min_span_days=3)) == ["holding-back"]


def test_order_of_the_entries_given_does_not_matter():
    assert build(three()).themes == build(list(reversed(three()))).themes


def test_prompted_and_unprompted_entries_are_counted_apart():
    entries = [
        make_entry("a", 0, ["holding-back"], question_id="asks-holding-back"),
        make_entry("b", 7, ["holding-back"], question_id="asks-holding-back"),
        make_entry("c", 20, ["holding-back"]),
    ]
    theme = build(entries).themes[0]
    assert (theme.count, theme.prompted_count, theme.unprompted_count) == (3, 2, 1)


def test_themes_seen_together_three_times_are_listed_with_their_answers():
    entries = [
        make_entry("a", 0, ["holding-back", "putting-off-task", "went-well"]),
        make_entry("b", 7, ["holding-back", "putting-off-task", "went-well"]),
        make_entry("c", 14, ["holding-back", "putting-off-task"]),
    ]
    theme = next(t for t in build(entries).themes if t.id == "holding-back")
    assert [(c.id, c.count, c.entry_ids) for c in theme.co_occurring] == [
        ("putting-off-task", 3, ["a", "b", "c"])
    ]


def follow_up(entry_id, day, themes, to):
    return make_entry(entry_id, day, themes).model_copy(update={"follow_up_to": to})


def test_an_answer_and_its_follow_ups_count_as_one_moment():
    themes = ["holding-back", "went-well"]
    chain = [
        make_entry("a", 0, themes),
        follow_up("b", 0.01, themes, "a"),
        follow_up("c", 0.02, themes, "b"),
    ]
    later = [make_entry("d", 14, themes), make_entry("e", 15, themes)]
    result = build(chain + later[:1])
    assert result.themes == []
    assert [(theme.count, theme.co_occurring) for theme in result.emerging] == [(4, [])] * 2

    theme = build(chain + later).themes[0]
    assert theme.recurring_since == START + timedelta(days=15)
    # the model asked about both themes in "b" and "c", so only the first answer brought them up
    assert theme.co_occurring[0].entry_ids == ["a", "d", "e"]
    assert (theme.count, theme.prompted_count) == (5, 2)


def test_a_follow_up_without_the_entry_it_follows_counts_on_its_own():
    entries = [follow_up(f"e{day}", day, ["holding-back"], "deleted") for day in (0, 7, 14)]
    assert theme_ids(build(entries)) == ["holding-back"]


def test_a_question_that_asks_for_both_themes_does_not_count_as_together():
    asks_both = [make_question("both", "functioning", ["holding-back", "putting-off-task"])]
    bank = QuestionBankV2(parse_questions_v2({"questions": asks_both}))
    themes = ["holding-back", "putting-off-task"]
    entries = [make_entry(f"e{n}", day, themes, "both") for n, day in enumerate((0, 7, 14))]
    result = compute(entries, [], CODEBOOK, bank)
    assert [theme.co_occurring for theme in result.themes] == [[], []]


def test_a_question_that_asks_for_one_of_two_themes_still_counts_as_together():
    themes = ["holding-back", "went-well"]
    entries = [make_entry(f"e{day}", day, themes, "asks-holding-back") for day in (0, 7, 14)]
    assert [len(theme.co_occurring) for theme in build(entries).themes] == [1, 1]


def test_the_opposite_code_from_before_the_theme_is_no_evidence_against():
    entries = [make_entry("spoke-up", 0, ["naming-a-need"]), *three(days=(1, 8, 15))]
    assert build(entries).themes[0].contradicting_entry_ids == []


def test_entries_with_the_opposite_code_are_listed_as_evidence_against():
    entries = three() + [
        make_entry("spoke-up", 10, ["naming-a-need"]),
        make_entry("unrelated", 11, ["went-well"]),
    ]
    theme = build(entries).themes[0]
    assert theme.contradicting_entry_ids == ["spoke-up"]


def test_acknowledged_theme_is_hidden_until_it_comes_up_again():
    acknowledged = [make_action("holding-back", "acknowledge", 15)]
    assert build(three(), acknowledged).themes == []

    again = three() + [make_entry("later", 21, ["holding-back"])]
    theme = build(again, acknowledged).themes[0]
    assert theme.count == 4
    assert theme.entries_since_acknowledged == 1


def test_theme_never_acknowledged_has_no_count_since():
    assert build(three()).themes[0].entries_since_acknowledged is None


def test_merged_theme_counts_as_the_one_it_was_merged_into():
    entries = [
        make_entry("a", 0, ["putting-off-task"]),
        make_entry("b", 7, ["holding-back"]),
        make_entry("c", 14, ["putting-off-task", "holding-back"]),
    ]
    result = build(entries, [make_action("putting-off-task", "merge", 15, into="holding-back")])
    assert theme_ids(result) == ["holding-back"]
    assert result.themes[0].entry_ids == ["a", "b", "c"]
    assert result.themes[0].co_occurring == []


def test_themes_merged_into_each_other_do_not_hang():
    actions = [
        make_action("holding-back", "merge", 1, into="putting-off-task"),
        make_action("putting-off-task", "merge", 2, into="holding-back"),
    ]
    assert len(build(three(), actions).themes) == 1


def test_renamed_theme_shows_the_new_label():
    result = build(three(), [make_action("holding-back", "rename", 1, label="Swallowing it")])
    assert result.themes[0].label == "Swallowing it"


def test_retired_theme_is_gone_from_the_list_and_from_other_themes():
    entries = [
        make_entry(f"e{n}", day, ["holding-back", "went-well"]) for n, day in enumerate((0, 7, 14))
    ]
    result = build(entries, [make_action("went-well", "retire", 1)])
    assert theme_ids(result) == ["holding-back"]
    assert result.themes[0].co_occurring == []


def test_theme_a_clinician_added_is_shown_below_the_thresholds():
    entries = [make_entry("a", 0, ["went-well"]), make_entry("b", 2, ["went-well"])]
    added = make_action(
        "mentions-brother", "add", 3, label="Mentions his brother", entry_ids=["a", "gone"]
    )
    theme = build(entries, [added]).themes[0]
    assert (theme.id, theme.label, theme.source) == (
        "mentions-brother",
        "Mentions his brother",
        "clinician",
    )
    # an id that is not one of this client's entries is ignored
    assert theme.entry_ids == ["a"]


def test_candidates_are_grouped_whatever_their_case_or_spacing():
    entries = [
        make_entry("a", 0, [], candidates=["Money  worries", "landlord"]),
        make_entry("b", 5, ["went-well"], candidates=["money worries"]),
    ]
    result = build(entries)
    assert [(c.text, c.count, c.entry_ids) for c in result.candidates] == [
        ("money worries", 2, ["a", "b"]),
        ("landlord", 1, ["a"]),
    ]
    assert result.candidates[0].last_seen == START + timedelta(days=5)


def test_themes_are_ordered_by_count_then_by_most_recent():
    entries = (
        [make_entry(f"h{n}", day, ["holding-back"]) for n, day in enumerate((0, 7, 14))]
        + [make_entry(f"p{n}", day, ["putting-off-task"]) for n, day in enumerate((1, 8, 15, 22))]
        + [make_entry(f"w{n}", day, ["went-well"]) for n, day in enumerate((2, 9, 16))]
    )
    assert theme_ids(build(entries)) == ["putting-off-task", "went-well", "holding-back"]


def test_long_answer_is_cut_at_a_word_for_the_passage():
    entries = three()
    entries[0] = make_entry("e0", 0, ["holding-back"], response="word " * 200)
    text = build(entries).themes[0].passages[0].text
    assert len(text) <= PASSAGE_LENGTH + 3
    assert text.endswith("word...")


def test_no_entries_gives_an_empty_map_with_a_time():
    now = START + timedelta(days=40)
    result = build([], now=now)
    assert (result.themes, result.candidates, result.generated_at) == ([], [], now)


def test_response_has_no_trend_or_score_fields():
    banned = (
        "trend",
        "slope",
        "score",
        "severity",
        "risk",
        "probab",
        "predict",
        "increas",
        "change",
    )
    names = set(MapTheme.model_fields) | set(MapResponse.model_fields)
    assert not [name for name in names if any(word in name for word in banned)]


def test_theme_below_the_thresholds_is_listed_as_emerging():
    result = build(three(days=(0, 7)))
    assert result.themes == []
    assert [theme.id for theme in result.emerging] == ["holding-back"]
    assert result.emerging[0].branch == "actions"
    assert result.emerging[0].recurring_since is None


def test_recurring_since_is_the_answer_that_met_both_thresholds():
    # the third answer is only ten days in, so it takes the fourth
    result = build(three(days=(0, 5, 10, 20, 30)))
    assert result.themes[0].recurring_since == START + timedelta(days=20)


def test_the_last_mark_on_an_answer_wins_and_the_rest_stay_unmarked():
    actions = [
        make_action("holding-back", "mark", 15, entry_ids=["e0", "e1"], effect="hindered"),
        make_action("holding-back", "mark", 16, entry_ids=["e1"], effect="helped"),
        make_action("holding-back", "mark", 17, entry_ids=["not-theirs"], effect="both"),
    ]
    assert build(three(), actions).themes[0].marks == {"e0": "hindered", "e1": "helped"}


def test_marks_follow_a_merge():
    actions = [
        make_action("putting-off-task", "mark", 15, entry_ids=["e0"], effect="helped"),
        make_action("putting-off-task", "merge", 16, into="holding-back"),
    ]
    entries = [make_entry("e0", 0, ["putting-off-task"]), *three()[1:]]
    assert build(entries, actions).themes[0].marks == {"e0": "helped"}


def link(source, target, day, label="often comes before"):
    return make_action(source, "link", day, into=target, label=label)


def test_only_links_a_person_drew_are_on_the_map():
    entries = [make_entry(f"e{n}", n, ["holding-back", "went-well"]) for n in range(3)]
    assert build(entries).links == []
    (drawn,) = build(entries, [link("holding-back", "went-well", 5, "helps with")]).links
    assert (drawn.source, drawn.target, drawn.label) == ("holding-back", "went-well", "helps with")


def test_link_goes_when_it_is_removed_or_when_one_end_is_not_on_the_map():
    entries = [make_entry("a", 0, ["holding-back", "went-well"])]
    drawn = link("holding-back", "went-well", 1)
    removed = make_action("holding-back", "unlink", 2, into="went-well")
    assert build(entries, [drawn, removed]).links == []
    assert build(entries, [link("holding-back", "putting-off-task", 1)]).links == []
    assert build(entries, [drawn, make_action("went-well", "retire", 2)]).links == []


def test_every_analyzed_answer_is_a_moment_in_date_order():
    flagged = make_entry("flagged", 3, []).model_copy(update={"analysis": None})
    entries = [make_entry("b", 7, []), make_entry("a", 0, ["went-well"]), flagged]
    assert [moment.entry_id for moment in build(entries).moments] == ["a", "b"]


def test_a_mark_made_after_a_merge_beats_every_older_one():
    actions = [
        make_action("holding-back", "mark", 15, entry_ids=["e0"], effect="helped"),
        make_action("putting-off-task", "mark", 16, entry_ids=["e0"], effect="hindered"),
        make_action("putting-off-task", "merge", 17, into="holding-back"),
        make_action("holding-back", "mark", 18, entry_ids=["e0"], effect="both"),
    ]
    assert build(three(), actions).themes[0].marks == {"e0": "both"}


def test_a_link_drawn_before_a_merge_can_be_redrawn_and_removed_after_it():
    entries = [make_entry("a", 0, ["holding-back", "went-well"])]
    before = [
        link("holding-back", "went-well", 1, "helps with"),
        link("putting-off-task", "went-well", 2),
        make_action("putting-off-task", "merge", 3, into="holding-back"),
    ]
    redrawn = [*before, link("holding-back", "went-well", 4, "feels the same as")]
    assert [drawn.label for drawn in build(entries, redrawn).links] == ["feels the same as"]
    removed = make_action("holding-back", "unlink", 5, into="went-well")
    assert build(entries, [*redrawn, removed]).links == []


def test_putting_back_a_theme_does_not_make_it_recurring():
    actions = [make_action("went-well", "retire", 3), make_action("went-well", "add", 4)]
    result = build([make_entry("a", 0, ["went-well"])], actions)
    assert theme_ids(result) == []
    assert [theme.id for theme in result.emerging] == ["went-well"]
