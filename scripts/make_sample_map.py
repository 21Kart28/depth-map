"""Build four files for the web page: sample.json, the example Map, from
scripts/sample_entries.json, labels.json, the plain name of each theme, names.json, its clinical
name and its kind, and areas.json, the themes of each area of the Map.

    python scripts/make_sample_map.py

It runs the same compute() as GET /map, so the example cannot show something the app does not.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from depthmap.codebook import load_codebook
from depthmap.map import MapResponse, ThemeAction, compute
from depthmap.models import Analysis, Entry
from depthmap.questions import load_bank

SOURCE = Path(__file__).with_name("sample_entries.json")
TARGET = Path(__file__).parents[1] / "web" / "src" / "sample.json"
LABELS = TARGET.with_name("labels.json")
NAMES = TARGET.with_name("names.json")
AREAS = TARGET.with_name("areas.json")


def build() -> MapResponse:
    data = json.loads(SOURCE.read_text(encoding="utf-8"))
    codebook, bank = load_codebook(), load_bank("v2")
    entries = [make_entry(item, bank, codebook.version) for item in data["entries"]]
    end = entries[-1].created_at
    actions = [
        ThemeAction(
            client_id="sample",
            theme_id=theme,
            action="mark",
            payload={"entry_ids": ids, "effect": effect},
            created_at=end,
        )
        for effect, themes in data["marks"].items()
        for theme, ids in themes.items()
    ]
    actions += [
        ThemeAction(
            client_id="sample",
            theme_id=source,
            action="link",
            payload={"into": target, "label": label},
            created_at=end,
        )
        for source, target, label in data["links"]
    ]
    return compute(entries, actions, codebook, bank, now=end)


def labels() -> dict[str, str]:
    return {code.id: code.label for code in load_codebook().codes}


def names() -> dict[str, dict]:
    return {
        code.id: {"clinical": code.clinical, "kind": code.kind} for code in load_codebook().codes
    }


def areas() -> list[dict]:
    book = load_codebook()
    return [
        {
            "label": branch.label,
            "themes": [code.id for code in book.codes if code.branch == branch.id],
        }
        for branch in book.branches
    ]


def make_entry(item: dict, bank, codebook_version: str) -> Entry:
    wish, other, own = item.get("episode", (None, None, None))
    analysis = Analysis(
        themes=item["themes"],
        candidate_themes=[],
        theme_confidence=[{"theme": theme, "confidence": "high"} for theme in item["themes"]],
        tone={"valence": 0, "arousal": 0, "labels": []},
        relational_episode=wish
        and {"wish": wish, "response_of_other": other, "response_of_self": own},
        change_talk=item.get("change_talk"),
        sustain_talk=item.get("sustain_talk"),
        reflection="Written by hand for the example, so there is no reflection.",
        follow_up_question="Not asked in the example?",
        client_emotion=item.get("feeling"),
        prompt_version="sample",
        codebook_version=codebook_version,
    )
    return Entry(
        id=item["id"],
        client_id="sample",
        question_id=item["question_id"],
        question_text=bank.get(item["question_id"]).text,
        response=item["text"],
        created_at=datetime.fromisoformat(item["date"]).replace(hour=20, tzinfo=UTC),
        analysis=analysis,
        prompt_version="sample",
        codebook_version=codebook_version,
        provider="sample",
    )


if __name__ == "__main__":
    TARGET.write_text(build().model_dump_json(indent=1) + "\n", encoding="utf-8")
    LABELS.write_text(json.dumps(labels(), indent=1) + "\n", encoding="utf-8")
    NAMES.write_text(json.dumps(names(), indent=1) + "\n", encoding="utf-8")
    AREAS.write_text(json.dumps(areas(), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {TARGET}, {LABELS}, {NAMES} and {AREAS}")
