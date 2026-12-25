"""Add up what people said about the model's replies.

    python eval/rate_replies.py mine.csv theirs.csv

run_themes.py --real saves a sheet named replies-*.csv. Give each person a copy. They write 1 for
yes or 0 for no in the last three columns, without seeing each other's sheet.
"""

import csv
import sys
from pathlib import Path

from run_themes import RULES


def read(path: Path) -> dict[str, list[int]]:
    """The ratings by answer id. An empty or odd cell stops the count and names the place."""
    ratings = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            for rule in RULES:
                if (row.get(rule) or "").strip() not in ("0", "1"):
                    raise SystemExit(f"{path.name}, {row['id']}: write 0 or 1 under {rule!r}")
            ratings[row["id"]] = [int(row[rule]) for rule in RULES]
    return ratings


def kappa(one: list[int], other: list[int]) -> float | None:
    """Cohen's kappa: how far two people agree beyond chance. None when both only ever say one
    thing, because then chance alone would make them agree."""
    agreed = sum(a == b for a, b in zip(one, other, strict=True)) / len(one)
    yes, other_yes = sum(one) / len(one), sum(other) / len(other)
    chance = yes * other_yes + (1 - yes) * (1 - other_yes)
    return None if chance == 1 else (agreed - chance) / (1 - chance)


def table(sheets: list[dict[str, list[int]]]) -> list[str]:
    ids = sorted(set.intersection(*(set(sheet) for sheet in sheets)))
    if not ids:
        raise SystemExit("the sheets have no answer in common")
    lines = [f"{len(ids)} replies, {len(sheets)} people", ""]
    lines += ["| rule | yes | same answer | kappa |", "| --- | --- | --- | --- |"]
    for i, rule in enumerate(RULES):
        columns = [[sheet[name][i] for name in ids] for sheet in sheets]
        yes = ", ".join(f"{sum(column)} of {len(ids)}" for column in columns)
        same = beyond_chance = "n/a"
        if len(columns) == 2:
            same = f"{sum(a == b for a, b in zip(*columns, strict=True))} of {len(ids)}"
            value = kappa(*columns)
            beyond_chance = "n/a" if value is None else f"{value:.2f}"
        lines.append(f"| {rule} | {yes} | {same} | {beyond_chance} |")
    return lines


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    print("\n".join(table([read(Path(name)) for name in sys.argv[1:]])))
