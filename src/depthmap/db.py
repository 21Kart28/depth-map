import sqlite3
from threading import Lock

from depthmap.migrate import migrate_sqlite

# the columns entries had in the first migration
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
}


# two first requests at once would both start the same migration, and one would fail
migrating = Lock()


class OldSchemaError(Exception):
    pass


class NameTaken(Exception):
    pass


class PersonGone(Exception):
    """Something was about to be stored for a person who has deleted themselves."""


class AnswersDeleted(Exception):
    """An answer was about to be stored that its writer sent before deleting all of theirs."""


class QuestionGone(Exception):
    """The answer a follow-up question was about was deleted while the new answer was read."""


def connect(path: str) -> sqlite3.Connection:
    """Open the database file and bring its tables up to date."""
    # seconds a write waits for another one to finish before it fails
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    # sqlite ignores REFERENCES unless this is switched on, and it has to be done per connection
    db.execute("PRAGMA foreign_keys = ON")
    # a file from before migrations keeps its entries table as it was, so one from an older
    # version can lack a column; checked first, since a migration would fail halfway on it
    columns = {row["name"] for row in db.execute("PRAGMA table_info(entries)")}
    if columns and ENTRY_COLUMNS - columns:
        db.close()
        raise OldSchemaError(f"{path} has an old schema, delete the file")
    with migrating:
        migrate_sqlite(db)
    return db
