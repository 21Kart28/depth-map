from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from test_store import make_entry

from depthmap.config import Settings
from depthmap.migrate import CREATE_LOG, migration_files
from depthmap.store import get_repository
from depthmap.store_postgres import PostgresRepository
from depthmap.store_sqlite import SQLiteRepository


def test_database_url_picks_postgres():
    url = "postgresql://user:pass@localhost/db"
    assert isinstance(
        get_repository(Settings(_env_file=None, database_url=url)), PostgresRepository
    )
    assert isinstance(get_repository(Settings(_env_file=None)), SQLiteRepository)


def test_database_url_is_hidden_in_repr():
    settings = Settings(_env_file=None, database_url="postgresql://user:hunter2@localhost/db")
    assert "hunter2" not in repr(settings)


def test_entries_survive_a_restart(postgres_url):
    entry = PostgresRepository(postgres_url).add(
        make_entry(), embedding=[0.25, -1.0], embedding_model="m"
    )
    reopened = PostgresRepository(postgres_url)
    assert reopened.get(entry.id) == entry
    assert reopened.list_with_embeddings("local", "m") == [(entry, [0.25, -1.0])]


def test_each_migration_runs_once(postgres_url):
    PostgresRepository(postgres_url).list()
    PostgresRepository(postgres_url).list()
    with psycopg.connect(postgres_url) as db:
        names = [row[0] for row in db.execute("SELECT name FROM schema_migrations")]
    assert names == [
        "0001_initial.sql",
        "0002_feedback.sql",
        "0003_model_use.sql",
        "0004_embedding_model.sql",
        "0005_model_calls.sql",
        "0006_people.sql",
        "0007_model_spending.sql",
        "0008_follow_up.sql",
        "0009_answers_deleted.sql",
        "0010_client_indexes.sql",
        "0011_sharing.sql",
        "0012_google_accounts.sql",
    ]


def migrate_before(db, name):
    """Run the files that come before this one, as an older version did."""
    db.execute(CREATE_LOG)
    for file, sql in migration_files("postgres"):
        if file < name:
            db.execute(sql)
            db.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (file,))


def test_a_new_version_and_a_delete_by_the_one_before_do_not_block_each_other(postgres_url):
    with psycopg.connect(postgres_url) as db, ThreadPoolExecutor() as pool:
        migrate_before(db, "0009")
        db.commit()
        # the first half of delete_person()
        db.execute("DELETE FROM sessions")
        db.execute("DELETE FROM people")
        starting = pool.submit(PostgresRepository(postgres_url).ping)
        with pytest.raises(TimeoutError):
            starting.result(0.5)
        db.execute("DELETE FROM entries")
        db.commit()
        starting.result(10)


def test_old_vectors_get_the_offline_name_by_their_size(postgres_url):
    insert = (
        "INSERT INTO entries (id, client_id, question_id, question_text, response, created_at,"
        " prompt_version, codebook_version, provider, embedding)"
        " VALUES (%s, 'local', 'q', 'q', 'text', now(), 'v2', 'test', 'fake', %s)"
    )
    with psycopg.connect(postgres_url) as db:
        migrate_before(db, "0004")
        db.execute(insert, ("e1", [0.5] * 64))
        db.execute(insert, ("e2", [0.5] * 1536))
    repo = PostgresRepository(postgres_url)
    ((entry, vector),) = repo.list_with_embeddings("local", "fake:hash-64")
    assert (entry.id, vector) == ("e1", [0.5] * 64)


def test_a_version_without_follow_ups_can_still_store_answers(postgres_url):
    repo = PostgresRepository(postgres_url)
    repo.ping()
    with psycopg.connect(postgres_url) as db:
        db.execute(
            "INSERT INTO entries (id, client_id, question_id, question_text, response, created_at,"
            " prompt_version, codebook_version, provider, embedding, embedding_model, risk) VALUES"
            " ('e1', 'local', 'q', 'q', 'text', now(), 'v2', 'test', 'fake', NULL, NULL, NULL)"
        )
    (entry,) = repo.list()
    assert (entry.id, entry.follow_up_to) == ("e1", None)


def test_times_come_back_in_utc_whatever_the_session_zone(postgres_url, monkeypatch):
    monkeypatch.setenv("PGTZ", "Asia/Kolkata")
    entry = PostgresRepository(postgres_url).add(make_entry())
    stored = PostgresRepository(postgres_url).get(entry.id)
    assert stored.model_dump_json() == entry.model_dump_json()


def test_a_database_as_main_left_it_is_brought_up_to_date(postgres_url):
    analysis = make_entry().analysis
    tables = ("questions", "entries", "analyses", "theme_actions", "feedback")
    with psycopg.connect(postgres_url) as db:
        # main has the first two files
        migrate_before(db, "0003")
        db.execute("INSERT INTO questions VALUES ('q', 'What?', 'avoidance')")
        db.execute(
            "INSERT INTO entries (id, client_id, question_id, question_text, response, created_at,"
            " prompt_version, codebook_version, provider, embedding) VALUES"
            " ('e', 'someone', 'q', 'What?', 'The call.', now(), 'v2', 'test', 'fake', %s)",
            ([0.5] * 64,),
        )
        db.execute("INSERT INTO analyses VALUES ('e', %s)", (analysis.model_dump_json(),))
        db.execute(
            "INSERT INTO theme_actions (client_id, theme_id, action, payload, created_at)"
            " VALUES ('someone', 'went-well', 'retire', '{}', now())"
        )
        db.execute(
            "INSERT INTO feedback (client_id, text, created_at) VALUES ('someone', 'Hi.', now())"
        )
    repo = PostgresRepository(postgres_url)
    (entry,) = repo.list("someone", limit=None)
    assert (entry.response, entry.analysis, entry.follow_up_to) == ("The call.", analysis, None)
    # 0004 names the model of a vector that came without one
    assert repo.list_with_embeddings("someone", "fake:hash-64") == [(entry, [0.5] * 64)]
    assert len(repo.list_actions("someone")) == len(repo.list_feedback("someone")) == 1
    with psycopg.connect(postgres_url) as db:
        counts = [db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in tables]
        files = db.execute("SELECT count(*) FROM schema_migrations").fetchone()[0]
    assert counts == [1] * 5
    assert files == len(migration_files("postgres"))
