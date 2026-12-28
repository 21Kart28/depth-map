"""Brings a database's tables up to date by running the .sql files it has not had yet.

Each file in migrations/sqlite or migrations/postgres runs once, in name order, and its name
goes into the schema_migrations table. A change to the tables is a new file; a file that has
already run is never edited.
"""

from importlib import resources

CREATE_LOG = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    name TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""


def migration_files(dialect: str) -> list[tuple[str, str]]:
    folder = resources.files("depthmap") / "migrations" / dialect
    files = [item for item in folder.iterdir() if item.name.endswith(".sql")]
    return sorted((item.name, item.read_text(encoding="utf-8")) for item in files)


def applied(db) -> set[str]:
    db.execute(CREATE_LOG)
    return {row["name"] for row in db.execute("SELECT name FROM schema_migrations")}


def migrate_sqlite(db) -> None:
    done = applied(db)
    for name, sql in migration_files("sqlite"):
        if name not in done:
            # without BEGIN and COMMIT a failure halfway would leave half a file applied
            db.executescript(
                f"BEGIN;\n{sql}\nINSERT INTO schema_migrations (name) VALUES ('{name}');\nCOMMIT;"
            )


def migrate_postgres(db) -> None:
    for name, sql in migration_files("postgres"):
        # a transaction for each file, so the tables one file locks are free again before the next:
        # the version before this one is still answering, and the two could block each other
        with db.transaction():
            # two app processes starting at once would both try to run the same file; this lock
            # makes the second one wait, then find the work done
            db.execute("SELECT pg_advisory_xact_lock(1)")
            if name not in applied(db):
                db.execute(sql)
                db.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (name,))
