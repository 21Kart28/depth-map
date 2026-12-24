import psycopg
from test_store import make_entry

from depthmap.config import Settings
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
    entry = PostgresRepository(postgres_url).add(make_entry(), embedding=[0.25, -1.0])
    reopened = PostgresRepository(postgres_url)
    assert reopened.get(entry.id) == entry
    assert reopened.list_with_embeddings("local") == [(entry, [0.25, -1.0])]


def test_each_migration_runs_once(postgres_url):
    PostgresRepository(postgres_url).list()
    PostgresRepository(postgres_url).list()
    with psycopg.connect(postgres_url) as db:
        names = [row[0] for row in db.execute("SELECT name FROM schema_migrations")]
    assert names == ["0001_initial.sql", "0002_feedback.sql", "0003_model_use.sql"]


def test_times_come_back_in_utc_whatever_the_session_zone(postgres_url, monkeypatch):
    monkeypatch.setenv("PGTZ", "Asia/Kolkata")
    entry = PostgresRepository(postgres_url).add(make_entry())
    stored = PostgresRepository(postgres_url).get(entry.id)
    assert stored.model_dump_json() == entry.model_dump_json()
