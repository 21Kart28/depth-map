"""The counts behind "Before your session"."""

from datetime import UTC, date, datetime, timedelta

from test_map import START, make_action, make_entry

from depthmap.brief import is_new
from depthmap.codebook import load_codebook
from depthmap.questions import load_bank
from depthmap.sharing import Share, client_page

CODEBOOK, BANK = load_codebook(), load_bank("v2")
ASKS = "avoid-01"
ASKED_THEME = "putting-off-task"


def page(entries, actions=(), last_session_on=None):
    themes = {theme for entry in entries for theme in entry.analysis.themes}
    share = Share(
        id="share",
        client_id="client",
        therapist_id="therapist",
        themes=sorted(themes),
        released=[entry.id for entry in entries],
        emergency="Call 911.",
        consent_version="2027-01-02",
        created_at=START,
        last_session_on=last_session_on,
        client_name="Nora",
    )
    return client_page(share, entries, list(actions), CODEBOOK, BANK, now=START + timedelta(90))


def on(day):
    return (START + timedelta(days=day)).date()


def ids(found):
    return [(each.theme, each.count, each.asked) for each in found]


def test_an_answer_from_the_day_of_the_session_counts_as_new():
    session = date(2026, 12, 19)
    written = [datetime(2026, 12, day, hour, tzinfo=UTC) for day, hour in ((18, 23), (19, 0))]
    assert [is_new(each, session) for each in written] == [False, True]
    assert not is_new(written[1], None)


def test_new_answers_and_first_themes_are_counted_from_the_last_session():
    entries = [
        make_entry("a", 0, ["holding-back"]),
        make_entry("b", 10, ["holding-back", "went-well"]),
        make_entry("c", 20, ["friendships", "went-well"]),
    ]
    brief = page(entries, last_session_on=on(10)).brief
    assert (brief.since, brief.total, brief.new, brief.first_themes) == (
        on(10),
        3,
        ["c", "b"],
        ["went-well", "friendships"],
    )
    assert (brief.first_on, brief.last_on) == (entries[0].created_at, entries[2].created_at)
    # without a date nothing is called new, and with nothing before it no theme is a first
    assert (page(entries).brief.new, page(entries).brief.first_themes) == ([], [])
    first = page(entries, last_session_on=on(-5)).brief
    assert (len(first.new), first.first_themes) == (3, [])


def test_a_theme_the_question_asked_about_is_no_first():
    before = make_entry("a", 0, ["holding-back"])
    asked = make_entry("b", 10, [ASKED_THEME, "self-kindness"], question_id=ASKS)
    assert page([before, asked], last_session_on=on(5)).brief.first_themes == ["self-kindness"]
    # a later answer that had it without being asked does not make it one
    later = make_entry("c", 12, [ASKED_THEME])
    assert page([before, asked, later], last_session_on=on(5)).brief.first_themes == [
        "self-kindness"
    ]


def test_recurring_is_three_answers_two_weeks_apart():
    entries = [make_entry(f"h{day}", day, ["holding-back"]) for day in (0, 7, 14)]
    entries += [make_entry(f"n{day}", day, ["naming-a-need"]) for day in (1, 15)]
    entries += [make_entry(f"r{day}", day, ["replaying-conversation"]) for day in (2, 5, 12)]
    (again,) = page(entries).brief.recurring
    assert (again.theme, again.count, again.answers) == ("holding-back", 3, ["h0", "h7", "h14"])
    assert again.last_on == entries[2].created_at


def test_every_recurring_theme_of_the_map_has_a_row_and_an_area_has_its_own_list():
    entries = [
        make_entry(f"w{day}", day, ["work-or-school", "went-well"]) for day in (0, 9, 18, 20)
    ]
    entries += [make_entry(f"p{day}", day, [ASKED_THEME], question_id=ASKS) for day in (1, 9, 18)]
    entries += [make_entry(f"h{day}", day, ["holding-back"]) for day in (2, 10, 17)]
    found = page(entries)
    # fewest asked about first, where the numbers are the same. All three: the page says so
    assert ids(found.brief.recurring) == [
        ("went-well", 4, 0),
        ("holding-back", 3, 0),
        (ASKED_THEME, 3, 3),
    ]
    assert ids(found.brief.areas) == [("work-or-school", 4, 0)]
    rows = {each.theme for each in found.brief.recurring + found.brief.areas}
    assert rows == {theme.id for theme in found.map.themes}


def test_marks_and_exceptions_go_under_what_went_differently():
    entries = [make_entry(f"h{day}", day, ["holding-back"]) for day in (0, 7, 14)]
    entries += [
        make_entry("said", 16, ["naming-a-need"]),
        make_entry("help", 18, ["holding-back"]),
    ]
    marks = [
        make_action("holding-back", "mark", 30, entry_ids=["help"], effect="helped"),
        make_action("holding-back", "mark", 30, entry_ids=["h0"], effect="hindered"),
    ]
    brief = page(entries, marks).brief
    assert [(each.answer, each.theme, each.why) for each in brief.different] == [
        ("help", "holding-back", "helped"),
        ("said", "naming-a-need", "other way"),
    ]
    assert brief.recurring[0].marks == {
        "helped": 1,
        "hindered": 1,
        "both": 0,
        "neither": 0,
        "unmarked": 2,
    }


def test_an_opposite_of_something_that_did_not_come_back_is_no_exception():
    entries = [make_entry("h", 0, ["holding-back"]), make_entry("said", 3, ["naming-a-need"])]
    assert page(entries).brief.different == []


def test_a_client_without_answers_has_an_empty_brief():
    brief = page([], last_session_on=on(0)).brief
    assert (brief.total, brief.first_on, brief.last_on) == (0, None, None)
    assert (
        brief.new == brief.recurring == brief.areas == brief.different == brief.first_themes == []
    )
