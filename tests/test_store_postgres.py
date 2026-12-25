import psycopg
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
    settings = Settings(_env_file=None, database_url="postgresql://user:secret@localhost/db")
    assert "secret" not in repr(settings)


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
    ]


def test_old_vectors_get_the_offline_name_by_their_size(postgres_url):
    before = [(name, sql) for name, sql in migration_files("postgres") if name < "0004"]
    insert = (
        "INSERT INTO entries (id, client_id, question_id, question_text, response, created_at,"
        " prompt_version, codebook_version, provider, embedding)"
        " VALUES (%s, 'local', 'q', 'q', 'text', now(), 'v2', 'test', 'fake', %s)"
    )
    with psycopg.connect(postgres_url) as db:
        db.execute(CREATE_LOG)
        for name, sql in before:
            db.execute(sql)
            db.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (name,))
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
