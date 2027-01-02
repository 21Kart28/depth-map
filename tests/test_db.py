import sqlite3
from array import array
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from importlib.resources import files
from unittest.mock import Mock

import pytest
from conftest import bearer
from fastapi.testclient import TestClient
from test_store import make_entry

from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.db import OldSchemaError, connect
from depthmap.providers import FakeProvider
from depthmap.store_postgres import PostgresRepository
from depthmap.store_sqlite import SQLiteRepository

# the entries table as it was before codebook_version was added
OLD_ENTRIES = """
CREATE TABLE entries (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    response TEXT NOT NULL,
    created_at TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    provider TEXT NOT NULL,
    embedding BLOB
);
"""


# the tables as they were just before migrations, with one entry in them
BEFORE_MIGRATIONS = files("depthmap").joinpath("migrations/sqlite/0001_initial.sql").read_text()
ONE_ENTRY = """
INSERT INTO entries VALUES ('e1', 'local', 'avoid-01', 'What did you put off?', 'The call.',
    '2026-01-01T00:00:00.000000+00:00', 'v2', 'test', 'fake', NULL);
"""


@pytest.fixture
def old_path(tmp_path):
    path = str(tmp_path / "old.db")
    with closing(sqlite3.connect(path)) as db:
        db.executescript(OLD_ENTRIES)
    return path


def test_new_file_gets_the_tables(tmp_path):
    with closing(connect(str(tmp_path / "new.db"))) as db:
        rows = db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    assert {row["name"] for row in rows} == {
        "questions",
        "entries",
        "analyses",
        "theme_actions",
        "feedback",
        "model_use",
        "model_calls",
        "ended_shares",
        "model_spending",
        "people",
        "sessions",
        "invitations",
        "shares",
        "released_answers",
        "share_views",
        "google_accounts",
        "schema_migrations",
    }


def test_analysis_needs_its_entry(tmp_path):
    with closing(connect(str(tmp_path / "new.db"))) as db, pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO analyses (entry_id, payload) VALUES ('no-such-entry', '{}')")


def test_old_schema_is_refused(old_path):
    with pytest.raises(OldSchemaError) as raised:
        connect(old_path)
    assert str(raised.value) == f"{old_path} has an old schema, delete the file"


def test_old_schema_stops_every_store_call(old_path):
    repo = SQLiteRepository(old_path)
    for call in (repo.list, lambda: repo.get("x"), lambda: repo.add(make_entry())):
        with pytest.raises(OldSchemaError):
            call()


def test_api_reports_an_old_schema(old_path, settings):
    app = create_app(settings=settings, provider=FakeProvider(), repo=SQLiteRepository(old_path))
    reply = TestClient(app).get("/entries", headers=bearer("any"))
    assert reply.status_code == 500
    assert reply.json() == {
        "error": "old_schema",
        "detail": f"{old_path} has an old schema, delete the file",
    }


def test_building_the_app_does_not_create_the_file(tmp_path):
    path = tmp_path / "unused.db"
    create_app(settings=Settings(_env_file=None, provider="fake", db_path=str(path)))
    assert not path.exists()


def test_file_from_before_migrations_is_upgraded(tmp_path):
    path = str(tmp_path / "before.db")
    with closing(sqlite3.connect(path)) as db:
        db.executescript(BEFORE_MIGRATIONS + ONE_ENTRY)
        db.execute(
            "INSERT INTO analyses VALUES ('e1', ?)",
            (make_entry().analysis.model_dump_json(),),
        )
        db.commit()
    (entry,) = SQLiteRepository(path).list()
    assert entry.id == "e1"
    assert entry.risk is None
    assert entry.analysis == make_entry().analysis


def test_a_version_without_follow_ups_can_still_store_answers(tmp_path):
    path = str(tmp_path / "new.db")
    with closing(connect(path)) as db, db:
        db.execute(
            "INSERT INTO entries (id, client_id, question_id, question_text, response, created_at,"
            " prompt_version, codebook_version, provider, embedding, embedding_model, risk) VALUES"
            " ('e1', 'local', 'q', 'q', 'text', '2026-01-01T00:00:00.000000+00:00', 'v2', 'test',"
            " 'fake', NULL, NULL, NULL)"
        )
    (entry,) = SQLiteRepository(path).list()
    assert (entry.id, entry.follow_up_to) == ("e1", None)


def test_old_vectors_get_the_offline_name_by_their_size(tmp_path):
    path = str(tmp_path / "before.db")
    with closing(sqlite3.connect(path)) as db:
        db.executescript(BEFORE_MIGRATIONS + ONE_ENTRY + ONE_ENTRY.replace("'e1'", "'e2'"))
        for entry_id, size in (("e1", 64), ("e2", 1536)):
            vector = array("f", [0.5] * size).tobytes()
            db.execute("UPDATE entries SET embedding = ? WHERE id = ?", (vector, entry_id))
        db.commit()
    ((entry, vector),) = SQLiteRepository(path).list_with_embeddings("local", "fake:hash-64")
    assert (entry.id, vector) == ("e1", [0.5] * 64)


def test_old_schema_without_a_vector_column_is_refused(tmp_path):
    path = str(tmp_path / "older.db")
    with closing(sqlite3.connect(path)) as db:
        db.executescript(OLD_ENTRIES.replace(",\n    embedding BLOB", ""))
    with pytest.raises(OldSchemaError):
        connect(path)


def test_each_migration_runs_once(tmp_path):
    path = str(tmp_path / "new.db")
    connect(path).close()
    with closing(connect(path)) as db:
        names = [row["name"] for row in db.execute("SELECT name FROM schema_migrations")]
    assert names == [
        "0001_initial.sql",
        "0002_risk_and_theme_actions.sql",
        "0003_feedback.sql",
        "0004_model_use.sql",
        "0005_embedding_model.sql",
        "0006_model_calls.sql",
        "0007_people.sql",
        "0008_model_spending.sql",
        "0009_follow_up.sql",
        "0010_answers_deleted.sql",
        "0011_sharing.sql",
        "0012_google_accounts.sql",
    ]


def test_first_requests_at_the_same_moment_all_work(tmp_path):
    repo = SQLiteRepository(str(tmp_path / "new.db"))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: repo.add(make_entry()), range(8)))
    assert len(repo.list()) == 8


def test_starting_the_app_brings_the_tables_up_to_date(tmp_path, settings):
    path = tmp_path / "new.db"
    with TestClient(create_app(settings, FakeProvider(), SQLiteRepository(str(path)))):
        assert path.exists()


def test_a_migration_that_fails_stops_the_start(tmp_path, settings, monkeypatch):
    monkeypatch.setattr("depthmap.db.migrate_sqlite", Mock(side_effect=sqlite3.OperationalError))
    app = create_app(settings, FakeProvider(), SQLiteRepository(str(tmp_path / "new.db")))
    with pytest.raises(sqlite3.OperationalError), TestClient(app):
        pass


def test_a_database_that_cannot_be_reached_does_not_stop_the_start(settings, caplog):
    # nothing listens on port 1
    repo = PostgresRepository("postgresql://nobody@127.0.0.1:1/none")
    with TestClient(create_app(settings, FakeProvider(), repo)) as client:
        assert client.get("/health").status_code == 200
    assert "no database at start-up" in caplog.text
