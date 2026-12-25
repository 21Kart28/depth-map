import csv

import pytest
from rate_replies import kappa, read, table
from run_themes import RULES, save_replies

REPLIES = [
    ("one", 'I said "later", again.', "You wrote “later”.", "What happened then?"),
    ("two", "We had soup.\nIt was good.", "You had soup.", "Who was there?"),
]


def fill_in(path, ratings):
    save_replies(path, REPLIES)
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert [row["answer"] for row in rows] == [reply[1] for reply in REPLIES]
    with path.open("w", encoding="utf-8", newline="") as file:
        sheet = csv.DictWriter(file, rows[0])
        sheet.writeheader()
        for row, given in zip(rows, ratings, strict=True):
            sheet.writerow(row | dict(zip(RULES, given, strict=True)))
    return path


def test_two_sheets_are_added_up(tmp_path):
    mine = read(fill_in(tmp_path / "mine.csv", ["111", "101"]))
    path = fill_in(tmp_path / "theirs.csv", ["111", "110"])
    theirs = read(path)
    assert list(mine.values()) == [[1, 1, 1], [1, 0, 1]]
    lines = table([mine, theirs])
    assert lines[0] == "2 replies, 2 people"
    assert lines[4:7] == [
        f"| {RULES[0]} | 2 of 2, 2 of 2 | 2 of 2 | n/a |",
        f"| {RULES[1]} | 1 of 2, 2 of 2 | 1 of 2 | 0.00 |",
        f"| {RULES[2]} | 2 of 2, 1 of 2 | 1 of 2 | 0.00 |",
    ]
    # as Excel saves it where the comma is in numbers
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file, delimiter=";").writerows([*rows, [""] * len(rows[0])])
    assert read(path) == theirs
    assert table([mine])[4] == f"| {RULES[0]} | 2 of 2 | n/a | n/a |"


def test_an_unfinished_sheet_names_the_place(tmp_path):
    with pytest.raises(SystemExit, match="mine.csv, two: write 0 or 1 under 'no advice"):
        read(fill_in(tmp_path / "mine.csv", ["111", ["1", "", "1"]]))


def test_sheets_that_do_not_belong_together_are_not_compared(tmp_path):
    path = fill_in(tmp_path / "mine.csv", ["111", "101"])
    mine = read(path)
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("You had soup.", "Another run wrote this."), encoding="utf-8")
    with pytest.raises(SystemExit, match="not two copies"):
        table([mine, read(path)])
    path.write_text(text + text.split("\n", 1)[1], encoding="utf-8")
    with pytest.raises(SystemExit, match="one is there twice"):
        read(path)
    path.write_bytes(text.encode("utf-16"))
    with pytest.raises(SystemExit, match="CSV with UTF-8"):
        read(path)


def test_kappa_is_agreement_beyond_chance():
    assert kappa([1, 1, 0, 0], [1, 0, 0, 0]) == 0.5
    assert kappa([1, 0], [1, 0]) == 1
    assert kappa([1, 1], [1, 1]) is None
