"""Build web/src/demo/snapshot.json, the copy of the example that the page shows until the server
has answered.

    python scripts/make_demo_snapshot.py

It asks the real API, as the made-up therapist and as each made-up client, for everything the page
asks for. The only differences: the day is fixed, and the ids have no random part in front. The page
moves the dates to today.
"""

import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from depthmap import made_up
from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.providers import FakeProvider
from depthmap.store_sqlite import SQLiteRepository

TARGET = Path(__file__).resolve().parent.parent / "web" / "src" / "demo" / "snapshot.json"
NOW = datetime(2027, 1, 2, 17, tzinfo=UTC)


def build() -> dict:
    with tempfile.TemporaryDirectory() as folder:
        repo = SQLiteRepository(str(Path(folder) / "example.db"))
        made = made_up.build(NOW, prefix="")
        # the tokens would have ended a day after the fixed day
        sessions = [each.model_copy(update={"expires_at": None}) for each in made.sessions]
        repo.add_made_up(made.people, sessions, made.entries, made.actions, made.shares)
        settings = Settings(_env_file=None, provider="fake", cors_origins="http://localhost:5173")
        app = TestClient(create_app(settings, FakeProvider(), repo))

        def get(path: str, token: str) -> dict:
            reply = app.get(path, headers={"Authorization": f"Bearer {token}"})
            reply.raise_for_status()
            return reply.json()

        # the clients first, so that their logs are empty as in a new set
        mine = {
            person.name: {
                "sharing": get("/me/sharing", person.token),
                "entries": get("/entries?limit=100", person.token),
                "question": get("/questions/next", person.token),
            }
            for person in made.demo.clients
        }
        therapist = made.demo.therapist
        clients = get("/therapist/clients", therapist.token)
        pages = {
            row["share_id"]: get(f"/therapist/clients/{row['share_id']}", therapist.token)
            for row in clients
        }
    now = NOW.isoformat().replace("+00:00", "Z")
    for page in pages.values():
        page["map"]["generated_at"] = now
    return {
        "now": now,
        "therapist": therapist.name,
        "clients": clients,
        "pages": pages,
        "mine": mine,
    }


if __name__ == "__main__":
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(json.dumps(build(), ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {TARGET}")
