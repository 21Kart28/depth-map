import sqlite3

from depthmap.migrate import migrate_sqlite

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
    """Open the database file and bring its tables up to date."""
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    # sqlite ignores REFERENCES unless this is switched on, and it has to be done per connection
    db.execute("PRAGMA foreign_keys = ON")
    migrate_sqlite(db)
    # a file from before migrations keeps its entries table as it was, so one from an older
    # version can still lack a column
    columns = {row["name"] for row in db.execute("PRAGMA table_info(entries)")}
    if ENTRY_COLUMNS - columns:
        db.close()
        raise OldSchemaError(f"{path} has an old schema, delete the file")
    return db
