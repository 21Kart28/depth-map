import csv
import traceback

import pytest

pytest.importorskip("sklearn")

from cssrs import LABELS, load, main, parse_posts, part, split

POSTS = ["The kettle is purple.", "We painted a fence, didn't we?"]
USERS = [f"person-{number}" for number in range(60)]


def write(folder, rows):
    path = folder / "posts.csv"
    with path.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([("User", "Post", "Label"), *rows])
    return path


def made_up_rows():
    return [(user, str(POSTS), list(LABELS)[n % 5]) for n, user in enumerate(USERS)]


def test_load_joins_the_posts_of_a_user(tmp_path):
    path = write(tmp_path, [("person-1", str(POSTS), "Ideation "), ("person-2", "[]", "Attempt")])
    assert load(path) == [("person-1", "\n\n".join(POSTS), "Ideation"), ("person-2", "", "Attempt")]


@pytest.mark.parametrize("cell", ["['One.', 'The ket", """['One.', "The ket"""])
def test_cut_off_posts_are_kept_up_to_the_cut(cell):
    assert parse_posts(cell) == ["One.", "The ket"]


def test_a_user_with_very_long_posts_is_read(tmp_path):
    path = write(tmp_path, [("person-1", str(["word " * 50_000]), "Attempt")])
    assert len(load(path)[0][1]) == 250_000


@pytest.mark.parametrize(
    "cell",
    ["kettle", "'The kettle is purple'", "[kettle]", "['kettle', 7]"],
    ids=["bare word", "one string", "word in a list", "a number in the list"],
)
def test_bad_post_names_the_row_and_not_the_text(tmp_path, cell):
    path = write(tmp_path, [("person-1", str(POSTS), "Attempt"), ("person-2", cell, "Attempt")])
    with pytest.raises(ValueError, match="^row 2: Post is not a list$") as error:
        load(path)
    printed = "".join(traceback.format_exception(error.value))
    assert "kettle" not in printed
    assert "person-2" not in printed
    assert error.value.__context__ is None


def test_bad_label_is_not_repeated(tmp_path):
    with pytest.raises(ValueError, match="^row 1: unknown label$"):
        load(write(tmp_path, [("person-1", str(POSTS), "kettle")]))


def test_second_row_for_a_user_stops(tmp_path):
    row = ("person-1", str(POSTS), "Attempt")
    with pytest.raises(ValueError, match="^row 2: this user already had a row$"):
        load(write(tmp_path, [row, row]))


def test_every_user_is_in_one_part_and_stays_there():
    rows = made_up_rows()
    train, test = split(rows)
    assert train and test
    assert sorted(train + test) == sorted(rows)
    more_train, more_test = split([("new-1", "", "Attempt"), *rows, ("new-2", "", "Ideation")])
    assert set(train) <= set(more_train)
    assert set(test) <= set(more_test)


def test_split_is_the_same_on_every_run():
    # written down from a first run, so a change here means users moved
    found = [part(user) for user in USERS[:6]]
    assert found == ["test", "train", "train", "train", "train", "test"]


def test_file_in_a_git_repository_is_refused(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    for path in (__file__, str(write(tmp_path, made_up_rows()))):
        monkeypatch.setattr("sys.argv", ["cssrs.py", path])
        with pytest.raises(SystemExit, match="git repository"):
            main()


def test_report_has_no_post_text_and_no_user(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["cssrs.py", str(write(tmp_path, made_up_rows()))])
    main()
    output = capsys.readouterr()
    assert "| flag everything |" in output.out
    printed = (output.out + output.err).lower()
    for secret in ("person-", "kettle", "purple", "painted", "fence"):
        assert secret not in printed
