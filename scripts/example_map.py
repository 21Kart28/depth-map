"""Writes the example Map on the web page: python scripts/example_map.py.

The answers are made up and their themes were picked by hand. Which themes reach the Map, and
what it says about them, comes from the same compute() the API uses.
"""

import json
from datetime import datetime
from pathlib import Path

from depthmap.codebook import load_codebook
from depthmap.map import compute
from depthmap.models import Analysis, Entry

OUTPUT = Path(__file__).parents[1] / "web" / "src" / "exampleMap.json"

# (date, themes, answer); friendships comes up twice, so it stays off the Map
ANSWERS = [
    (
        "2026-11-09",
        ["putting-off-task"],
        "I opened the lease email, read it twice and closed it again.",
    ),
    (
        "2026-11-12",
        ["holding-back", "friendships"],
        "Maya asked if I minded her cancelling. I said it was fine. It wasn't.",
    ),
    (
        "2026-11-17",
        ["putting-off-task"],
        "I said I'd call the landlord at lunch. I cleaned the kitchen instead.",
    ),
    (
        "2026-11-21",
        ["went-well"],
        "I cooked for my brother and we talked until midnight.",
    ),
    (
        "2026-11-24",
        ["holding-back"],
        "My manager asked for concerns. I had two and said the plan looked good.",
    ),
    (
        "2026-11-30",
        ["putting-off-task"],
        "The landlord rang and I let it go to voicemail. I still haven't listened to it.",
    ),
    (
        "2026-12-04",
        ["went-well"],
        "I went back to the climbing gym after a month off.",
    ),
    (
        "2026-12-08",
        ["holding-back", "friendships"],
        "Maya was late again. I made a joke about it and left out that I'd been waiting an hour.",
    ),
    (
        "2026-12-13",
        ["putting-off-task"],
        "The lease is due Friday. I made a list of what to ask and sent nothing.",
    ),
    (
        "2026-12-16",
        ["went-well"],
        "I called the landlord. It took four minutes.",
    ),
]


def example_map() -> dict:
    codebook = load_codebook()
    entries = [
        Entry(
            id=f"example-{number}",
            question_id="example",
            question_text="example",
            response=answer,
            created_at=datetime.fromisoformat(f"{date}T18:00:00Z"),
            analysis=Analysis(
                themes=themes,
                candidate_themes=[],
                theme_confidence=[{"theme": theme, "confidence": "high"} for theme in themes],
                tone={"valence": 0, "arousal": 0, "labels": []},
                relational_episode=None,
                change_talk=None,
                sustain_talk=None,
                reflection="Not shown. The Map uses only the themes, the date and the answer.",
                follow_up_question="Not shown?",
                prompt_version="example",
                codebook_version=codebook.version,
            ),
            prompt_version="example",
            codebook_version=codebook.version,
            provider="example",
        )
        for number, (date, themes, answer) in enumerate(ANSWERS, start=1)
    ]
    shown = {"id", "label", "count", "first_seen", "last_seen", "passages"}
    themes = compute(entries, [], codebook).themes
    return {"themes": [theme.model_dump(mode="json", include=shown) for theme in themes]}


if __name__ == "__main__":
    OUTPUT.write_text(json.dumps(example_map(), indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT}")
