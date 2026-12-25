import os
from datetime import UTC, datetime

import psycopg
import pytest
from fastapi.testclient import TestClient

from depthmap.accounts import token_hash
from depthmap.api import create_app
from depthmap.config import Settings
from depthmap.models import Person, Session
from depthmap.providers import FakeProvider
from depthmap.store import InMemoryRepository
from depthmap.store_postgres import PostgresRepository
from depthmap.store_sqlite import SQLiteRepository


@pytest.fixture(autouse=True)
def offline_env(monkeypatch):
    # the suite must never reach the real API, even from a shell that has a key
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)
    monkeypatch.delenv("DEPTHMAP_DATABASE_URL", raising=False)
    monkeypatch.setenv("DEPTHMAP_PROVIDER", "fake")


@pytest.fixture(autouse=True)
def quick_hashes(monkeypatch):
    # the real setting takes an eighth of a second, for every sign-in in the suite
    monkeypatch.setattr("depthmap.accounts.N", 2)


def add_guests(repo, *names):
    """Guests whose id is their name, and whose token is too."""
    for name in names:
        repo.add_person(Person(id=name))
        session = Session(token_hash=token_hash(name), person_id=name, expires_at=None)
        repo.add_session(session)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def guest_client(app, repo, name="local", **options):
    """A client that sends the token of the guest with this name."""
    if repo.find_person(token_hash(name), datetime.now(UTC)) is None:
        add_guests(repo, name)
    return TestClient(app, headers=bearer(name), **options)


@pytest.fixture
def settings():
    return Settings(_env_file=None, provider="fake")


@pytest.fixture
def postgres_url():
    url = os.environ.get("DEPTHMAP_TEST_DATABASE_URL")
    if not url:
        pytest.skip("DEPTHMAP_TEST_DATABASE_URL is not set")
    # every test starts from an empty database, so the migrations run again each time
    with psycopg.connect(url, autocommit=True) as db:
        db.execute("DROP SCHEMA public CASCADE")
        db.execute("CREATE SCHEMA public")
    return url


@pytest.fixture(params=["memory", "sqlite", "postgres"])
def repo(request, tmp_path):
    if request.param == "memory":
        return InMemoryRepository()
    if request.param == "sqlite":
        return SQLiteRepository(str(tmp_path / "test.db"))
    return PostgresRepository(request.getfixturevalue("postgres_url"))


@pytest.fixture
def make_client(settings, repo):
    def make(provider=None, **options):
        app = create_app(settings=settings, provider=provider or FakeProvider(), repo=repo)
        return guest_client(app, repo, **options)

    return make


@pytest.fixture
def client(make_client):
    return make_client()
