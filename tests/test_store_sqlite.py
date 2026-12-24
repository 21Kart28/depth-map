from contextlib import closing

from test_store import make_entry

from depthmap.db import connect
from depthmap.store_sqlite import SQLiteRepository


def test_entries_survive_a_restart(tmp_path):
    path = str(tmp_path / "test.db")
    entry = SQLiteRepository(path).add(make_entry())
    reopened = SQLiteRepository(path)
    assert reopened.get(entry.id) == entry
    assert reopened.list() == [entry]


def test_embeddings_survive_a_restart(tmp_path):
    path = str(tmp_path / "test.db")
    entry = SQLiteRepository(path).add(make_entry(), embedding=[0.25, -1.0], embedding_model="m")
    assert SQLiteRepository(path).list_with_embeddings("local", "m") == [(entry, [0.25, -1.0])]


def test_embedding_takes_four_bytes_a_number(tmp_path):
    path = str(tmp_path / "test.db")
    SQLiteRepository(path).add(make_entry(), embedding=[0.0] * 64, embedding_model="m")
    with closing(connect(path)) as db:
        (size,) = db.execute("SELECT length(embedding) FROM entries").fetchone()
    assert size == 256
