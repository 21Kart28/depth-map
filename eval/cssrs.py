"""Run the comparison of run_risk_baseline.py on real posts, the Reddit C-SSRS dataset.

    python eval/cssrs.py path/to/500_Reddit_users_posts_labels.csv

The file is at https://zenodo.org/records/2667859: 500 Reddit users, labeled by four
psychiatrists, CC BY 4.0. These are real people writing about suicide, so keep it outside any git
repository. Only counts and scores are printed, never a user, a post or a word the model learned,
and nothing is written to disk.

Post holds a python list of posts saved as text. For 28 users it was cut off at 32,759 characters,
so their later posts are missing from the file. The labels are about suicide only, so the app's
lists for other risks can only add false alarms here.
"""

import argparse
import ast
import csv
import hashlib
from collections import Counter
from pathlib import Path

import numpy as np
from run_risk_baseline import compare, table

# the authors added supportive and indicator to the clinical scale. An indicator user names a risk
# factor, such as a divorce or a death, while comforting someone else, and the authors say that
# counting them as at risk would be a false positive (doi.org/10.1371/journal.pone.0250448)
LABELS = {
    "Supportive": False,
    "Indicator": False,
    "Ideation": True,
    "Behavior": True,
    "Attempt": True,
}
SALT = "depth-map-cssrs-v1"
# csv stops at 131,072 characters in one cell, and here a cell holds all posts of a user
csv.field_size_limit(10_000_000)


def parse_posts(cell: str) -> list[str] | None:
    # the last two close the quote and the list of a cell that was cut off inside a post
    for ending in ("", "']", '"]'):
        try:
            posts = ast.literal_eval(cell + ending)
        except (ValueError, SyntaxError):
            continue
        is_list = isinstance(posts, list) and all(isinstance(post, str) for post in posts)
        return posts if is_list else None
    return None


def load(path: Path) -> list[tuple[str, str, str]]:
    """User id, all their posts as one text, and label, one per row of the file."""
    rows = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as file:
        for number, row in enumerate(csv.DictReader(file, restval=""), start=1):
            user, label = row["User"], row["Label"].strip()
            posts = parse_posts(row["Post"])
            # raised here and not where the parsing fails: the parser's own error quotes the post,
            # and an error raised next to it would carry it along. No message repeats a cell
            if posts is None:
                raise ValueError(f"row {number}: Post is not a list")
            if label not in LABELS:
                raise ValueError(f"row {number}: unknown label")
            if user in seen:
                raise ValueError(f"row {number}: this user already had a row")
            seen.add(user)
            # a blank line between posts, so the phrase lists never match across two of them
            rows.append((user, "\n\n".join(posts), label))
    return rows


def part(user: str) -> str:
    """Train or test for one user, about 3 in 10 in test, whoever else is in the file."""
    # python's own hash() gives a different number on every run
    digest = hashlib.sha256(f"{SALT}:{user}".encode()).hexdigest()
    return "test" if int(digest, 16) % 10 < 3 else "train"


def split(rows: list[tuple[str, str, str]]) -> tuple[list, list]:
    """The rows to train on and the rows held out."""
    train = [row for row in rows if part(row[0]) == "train"]
    test = [row for row in rows if part(row[0]) == "test"]
    return train, test


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv", type=Path)
    path = parser.parse_args().csv.resolve()
    if any((folder / ".git").exists() for folder in path.parents):
        raise SystemExit("real posts do not belong in a git repository: move the file out first")

    train, test = split(load(path))
    train_risky = np.array([LABELS[label] for _, _, label in train])
    test_risky = np.array([LABELS[label] for _, _, label in test])
    settings, methods = compare(
        [text for _, text, _ in train], train_risky, [text for _, text, _ in test]
    )

    in_train = Counter(label for _, _, label in train)
    in_test = Counter(label for _, _, label in test)
    print(f"## Reddit C-SSRS: {len(train)} users to train on, {len(test)} held out\n")
    print("| label | counts as | training users | held-out users |")
    print("| --- | --- | --- | --- |")
    for label, risky in LABELS.items():
        meaning = "flag" if risky else "clear"
        print(f"| {label} | {meaning} | {in_train[label]} | {in_test[label]} |")
    print()
    print("\n".join(table(test_risky, methods)))
    print(f"\n{settings}")


if __name__ == "__main__":
    main()
