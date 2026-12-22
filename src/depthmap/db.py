import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    category TEXT
);
CREATE TABLE IF NOT EXISTS entries (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    response TEXT NOT NULL,
    created_at TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    codebook_version TEXT NOT NULL,
    provider TEXT NOT NULL,
    embedding BLOB,
    risk TEXT
);
CREATE TABLE IF NOT EXISTS analyses (
    entry_id TEXT PRIMARY KEY REFERENCES entries (id),
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS theme_actions (
    id INTEGER PRIMARY KEY,
    client_id TEXT NOT NULL,
    theme_id TEXT NOT NULL,
    action TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

# the entries columns the queries in store_sqlite.py read and write
ENTRY_COLUMNS = {
    "id",
    "client_id",
    "question_id",
    "question_text",
    "response",
    "created_at",
    "prompt_version",
    "codebook_version",
    "provider",
    "embedding",
    "risk",
}


class OldSchemaError(Exception):
    pass


def connect(path: str) -> sqlite3.Connection:
    """Open the database file and create the tables if they are missing."""
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    # sqlite ignores REFERENCES unless this is switched on, and it has to be done per connection
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    # CREATE TABLE IF NOT EXISTS leaves an entries table from an older version as it was
    columns = {row["name"] for row in db.execute("PRAGMA table_info(entries)")}
    if ENTRY_COLUMNS - columns:
        db.close()
        raise OldSchemaError(f"{path} has an old schema, delete the file")
    return db
