"""Score the themes that come back on whole Maps, for the made-up people in eval/people.json.

    python eval/run_map.py          the offline keyword provider
    python eval/run_map.py --real   the model in the settings (sends every answer to it),
                                    and saves the result in eval/results/

Every answer goes through the app's pipeline, and compute() builds each person's Map twice: from
the themes that were picked and from the labels. The first Map is right where it shows the same
themes as the second.

The people, answers and labels are made up and unreviewed.
"""

import argparse
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from tempfile import mkdtemp
from types import SimpleNamespace

import numpy as np
from real_run import CapReached, call_table, prompt_label, real_provider, real_settings, save
from run_replies import NO_REPLY
from run_retrieval import interval
from run_themes import score

from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.map import MapResponse, compute
from depthmap.models import Analysis, Entry, Person
from depthmap.pipeline import Pipeline
from depthmap.questions import load_bank
from depthmap.store_sqlite import SQLiteRepository
from depthmap.trace import summarize

CASES = Path(__file__).with_name("people.json")
LIMITS = """\
What this cannot show:
- whether real people's themes come back: the answers and the labels were made up by the project
  that wrote the themes, and nobody has reviewed them
- whether 3 answers over 14 days is the right rule: both Maps use it, so the last table says how
  often a rule gives the same Map as the labels, not which rule a person would agree with
- how a single theme does: most come back for one person only
- how the Map does with many answers: 27 of the 29 themes that should show have exactly 3 labels,
  the fewest that count, so one miss takes them off. That is also why the row for 4 says little
- much by an empty Map being right: 2 of the 10 people should have nothing coming back
- answers to follow-up questions: there are none here""".splitlines()


def build_map(
    answers: list[dict], themes: dict[str, set[str]], min_entries: int = 3
) -> MapResponse:
    """The Map of one person whose answers have these themes, by answer id.

    An answer that is not in themes got no analysis and is not on the Map, as in the app.
    """
    entries = [
        Entry(
            id=answer["id"],
            question_id=answer["question_id"],
            question_text="",
            response=answer["text"],
            created_at=datetime.fromisoformat(answer["date"]).replace(tzinfo=UTC),
            # compute() reads the themes; the rest only has to be there
            analysis=Analysis(
                themes=[],
                candidate_themes=[],
                theme_confidence=[],
                tone={"valence": 0, "arousal": 0, "labels": []},
                relational_episode=None,
                change_talk=None,
                sustain_talk=None,
                reflection="-" * 40,
                follow_up_question="What happened?",
                prompt_version="",
                codebook_version="",
            ).model_copy(update={"themes": sorted(themes[answer["id"]])}),
            prompt_version="",
            codebook_version="",
            provider="",
        )
        for answer in answers
        if answer["id"] in themes
    ]
    return compute(entries, [], load_codebook(), min_entries=min_entries)


def coming_back(answers: list[dict], themes: dict[str, set[str]], min_entries: int = 3) -> set[str]:
    return {theme.id for theme in build_map(answers, themes, min_entries).themes}


def near_misses(answers: list[dict], themes: dict[str, set[str]]) -> set[str]:
    """Themes in 2 or more answers that do not count as coming back."""
    return {theme.id for theme in build_map(answers, themes).emerging if theme.count >= 2}


def share(hits: list[tuple[str, bool]]) -> str:
    """Hits out of all, with a 95% interval from drawing whole people again and again."""
    if not hits:
        return "0 of 0"
    values = [float(hit) for _, hit in hits]
    text = f"{sum(hit for _, hit in hits)} of {len(hits)}, {np.mean(values):.2f}"
    low, high = interval(values, [SimpleNamespace(situation=person) for person, _ in hits])
    return text + (f" ({low:.2f} to {high:.2f})" if low < high else " (no interval)")


def compare(
    people: dict[str, dict], labels: dict, picks: dict, min_entries: int = 3
) -> tuple[dict[str, tuple[set[str], set[str]]], list[str]]:
    """Each person's themes by the labels and by the picks, and the cells that sum them up."""
    maps = {
        person: tuple(
            coming_back(case["answers"], themes, min_entries) for themes in (labels, picks)
        )
        for person, case in people.items()
    }
    right = [(p, code in should) for p, (should, shown) in maps.items() for code in shown]
    found = [(p, code in shown) for p, (should, shown) in maps.items() for code in should]
    exact = [(p, should == shown) for p, (should, shown) in maps.items()]
    return maps, [share(right), share(found), share(exact)]


def report(people: dict[str, dict], picks: dict[str, set[str]]) -> list[str]:
    labels = {a["id"]: set(a["themes"]) for case in people.values() for a in case["answers"]}
    maps, (right, found, exact) = compare(people, labels, picks)
    near = [
        (person, code in maps[person][1])
        for person, case in people.items()
        for code in near_misses(case["answers"], labels)
    ]
    pairs = [(themes, picks.get(name, set())) for name, themes in labels.items()]
    _, total = score(pairs, load_codebook().active_ids())
    lines = [
        "| themes that come back | |",
        "| --- | --- |",
        f"| shown on a Map, and right | {right} |",
        f"| should show, and shown | {found} |",
        f"| near misses, shown wrongly | {share(near)} |",
        f"| Maps exactly right | {exact} |",
        "",
        "In brackets: 95% intervals from drawing whole people again. No interval means that every",
        "draw gave the same share, not that the share is certain.",
        "",
        "| one answer at a time | |",
        "| --- | --- |",
        f"| picked, and right | {total.right} of {total.right + total.wrong} |",
        f"| labeled, and picked | {total.right} of {total.right + total.missed} |",
        "",
        "| person | should show | missed | shown wrongly |",
        "| --- | --- | --- | --- |",
    ]
    for person, (should, shown) in maps.items():
        missed, wrong = (
            ", ".join(sorted(codes)) or "none" for codes in (should - shown, shown - should)
        )
        lines.append(f"| {person} | {len(should)} | {missed} | {wrong} |")
    lines += [
        "",
        "The same picks, with another number of answers needed over the same 14 days:",
        "",
        "| answers needed | shown, and right | should show, and shown | Maps exactly right |",
        "| --- | --- | --- | --- |",
    ]
    for number in (2, 3, 4):
        _, cells = compare(people, labels, picks, number)
        lines.append(f"| {number} | {' | '.join(cells)} |")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--real", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.INFO)
    settings = real_settings() if args.real else Settings(_env_file=None, provider="fake")
    repo = SQLiteRepository(str(Path(mkdtemp()) / "map.db"))
    # not over the API, which takes 30 answers in ten minutes from one address
    pipeline = Pipeline(settings, real_provider(settings), None, repo)
    bank = load_bank("v2")

    people = json.loads(CASES.read_text(encoding="utf-8"))["people"]
    picks, not_scored, different = {}, [], []
    for person, case in people.items():
        repo.add_person(Person(id=person))
        for answer in case["answers"]:
            name, labeled = answer["id"], set(answer["themes"])
            try:
                entry = pipeline.submit(bank.get(answer["question_id"]), answer["text"], person)
            except NO_REPLY as error:
                not_scored.append(f"- {name}: {error}")
                continue
            if not isinstance(entry, Entry):
                not_scored.append(f"- {name}: flagged as risk")
                continue
            picked = picks[name] = set(entry.analysis.themes)
            if labeled != picked:
                extra = ", ".join(sorted(picked - labeled)) or "nothing"
                missed = ", ".join(sorted(labeled - picked)) or "nothing"
                different.append(f"- {name}: added {extra}, missed {missed}")

    if not picks:
        raise SystemExit("no answer was scored, nothing saved")
    answers = sum(len(case["answers"]) for case in people.values())
    lines = [
        f"## Whole Maps: {pipeline.provider.name} provider, {len(people)} people, "
        f"{len(picks)} of {answers} answers",
        "",
        *report(people, picks),
        "",
        *LIMITS,
        "",
        "Not scored, so not on the Map, and their labels count as missed:",
        *(not_scored or ["none"]),
        "",
        "Different from the labels:",
        *(different or ["none"]),
        "",
        *call_table(summarize(repo.list_model_calls(limit=1000))),
    ]
    text = "\n".join(lines)
    print(text)
    if args.real:
        prompts = prompt_label("analysis")
        if settings.risk_classifier:
            prompts += ", " + prompt_label("risk check")
        print(f"\nsaved {save('map', settings.model, prompts, text)}")


if __name__ == "__main__":
    try:
        main()
    except CapReached as stop:
        raise SystemExit(str(stop)) from None
