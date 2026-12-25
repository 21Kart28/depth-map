"""Add up what people said about the model's replies.

    python eval/rate_replies.py mine.csv theirs.csv
    python eval/rate_replies.py --faults sheet.csv    what a program can count, without ratings

run_themes.py --real saves a sheet named replies-*.csv. Give each person a copy. They write 1 for
yes or 0 for no in the last three columns, without seeing each other's sheet.
"""

import csv
import sys
from pathlib import Path

from run_themes import FAULTS, RULES, faults


def read(path: Path) -> dict[tuple[str, str], list[int]]:
    """The ratings by answer id and reply. Anything odd stops the count and names the place."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    except UnicodeDecodeError:
        raise SystemExit(f"{path.name}: save it again as CSV with UTF-8") from None
    # Excel writes semicolons in countries where the comma is in numbers
    separator = max(",;\t", key=lines[0].count) if lines else ","
    ratings = {}
    for row in csv.DictReader(lines, delimiter=separator):
        if not any(row.values()):
            continue
        for rule in RULES:
            if (row.get(rule) or "").strip() not in ("0", "1"):
                raise SystemExit(f"{path.name}, {row.get('id')}: write 0 or 1 under {rule!r}")
        # the reply too, because every run has the same ids
        key = row["id"], " ".join(row["reflection"].split())
        if key in ratings:
            raise SystemExit(f"{path.name}: {row['id']} is there twice")
        ratings[key] = [int(row[rule]) for rule in RULES]
    if not ratings:
        raise SystemExit(f"{path.name}: no ratings")
    return ratings


def count_faults(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    found = [faults(row["answer"], row["reflection"], row["question back"]) for row in rows]
    lines = [f"- {fault}: {sum(fault in f for f in found)} of {len(rows)}" for fault in FAULTS]
    return [*lines, f"- any of them: {sum(map(bool, found))} of {len(rows)}"]


def kappa(one: list[int], other: list[int]) -> float | None:
    """Cohen's kappa: how far two people agree beyond chance. None when both only ever say one
    thing, because then chance alone would make them agree."""
    agreed = sum(a == b for a, b in zip(one, other, strict=True)) / len(one)
    yes, other_yes = sum(one) / len(one), sum(other) / len(other)
    chance = yes * other_yes + (1 - yes) * (1 - other_yes)
    return None if chance == 1 else (agreed - chance) / (1 - chance)


def table(sheets: list[dict[tuple[str, str], list[int]]]) -> list[str]:
    ids = sorted(sheets[0])
    if any(set(sheet) != set(ids) for sheet in sheets):
        raise SystemExit("the sheets are not two copies of the same one")
    lines = [f"{len(ids)} replies, {len(sheets)} people", ""]
    lines += ["| rule | yes | same answer | kappa |", "| --- | --- | --- | --- |"]
    for i, rule in enumerate(RULES):
        columns = [[sheet[name][i] for name in ids] for sheet in sheets]
        yes = ", ".join(f"{sum(column)} of {len(ids)}" for column in columns)
        same = beyond_chance = "n/a"
        if len(columns) == 2:
            same = f"{sum(a == b for a, b in zip(*columns, strict=True))} of {len(ids)}"
            value = kappa(*columns)
            # + 0 turns -0.0 into 0.0
            beyond_chance = "n/a" if value is None else f"{round(value, 2) + 0:.2f}"
        lines.append(f"| {rule} | {yes} | {same} | {beyond_chance} |")
    if len(sheets) == 2:
        # 24 of 25 the same can still give a kappa of 0
        lines += [
            "",
            "Kappa can be 0 when nearly every rating is the same. Give the counts too.",
        ]
    return lines


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    if sys.argv[1] == "--faults":
        print("\n".join(count_faults(Path(sys.argv[-1]))))
        raise SystemExit
    print("\n".join(table([read(Path(name)) for name in sys.argv[1:]])))
