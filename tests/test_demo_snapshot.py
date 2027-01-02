"""web/src/demo/snapshot.json is what the API gives, so the page's first view is the real one."""

import json
import runpy
from pathlib import Path

import pytest

from depthmap import made_up

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = runpy.run_path(str(ROOT / "scripts" / "make_demo_snapshot.py"))


@pytest.fixture(scope="module")
def snapshot():
    return json.loads(SCRIPT["TARGET"].read_text(encoding="utf-8"))


def test_the_snapshot_is_up_to_date(snapshot):
    # after a change to the made-up clients, the codebook's names or the page's shape:
    # python scripts/make_demo_snapshot.py
    assert SCRIPT["build"]() == snapshot


def test_the_therapists_half_has_nothing_a_client_kept_back(snapshot):
    seen = json.dumps([snapshot["clients"], snapshot["pages"]], ensure_ascii=False)
    for client in made_up.load()["clients"]:
        for item in client["entries"]:
            there = item["text"][:60] in seen
            assert there == made_up.is_released(item, client), item["key"]


def test_no_token_is_in_the_snapshot(snapshot):
    assert "token" not in json.dumps(snapshot)
