"""Which account a Google account opens, and a guest's answers moving into an account.

One class for both databases: the SQL is the same.
"""

import sqlite3
from contextlib import closing, contextmanager

import psycopg

from depthmap.db import NameTaken, PersonGone, connect
from depthmap.models import Person
from depthmap.store_postgres import PostgresRepository, to_person
from depthmap.store_sqlite import in_utc

TAKEN = (sqlite3.IntegrityError, psycopg.errors.UniqueViolation)
# everything that belongs to a guest. A guest has no rows in shares or share_views: only an account
# or a made-up person can accept an invitation, and only a therapist can look
WRITTEN = ("entries", "theme_actions", "feedback", "model_calls")


class GoogleInUse(Exception):
    """This Google account opens another account, or this account has one already."""


class AccountStore:
    def __init__(self, repo):
        self._repo = repo
        self._postgres = isinstance(repo, PostgresRepository)

    @contextmanager
    def _open(self):
        """One transaction. Gives a function that runs a statement written with ? for a value."""
        if self._postgres:
            with self._repo.connect() as db:
                yield lambda sql, *values: db.execute(sql.replace("?", "%s"), values)
        else:
            with closing(connect(self._repo.path)) as db, db:
                # takes the write lock now, so nothing read below can change before the commit
                db.execute("BEGIN IMMEDIATE")
                yield lambda sql, *values: db.execute(sql, values)

    def _lock(self, run, *ids: str) -> None:
        if self._postgres:
            run("SELECT 1 FROM people WHERE id = ANY(?) ORDER BY id FOR UPDATE", list(ids))

    def find(self, google_key: str) -> Person | None:
        with self._open() as run:
            row = run(
                "SELECT people.* FROM google_accounts JOIN people ON people.id = person_id"
                " WHERE google_key = ?",
                google_key,
            ).fetchone()
        if self._postgres:
            return to_person(row)
        return Person(**row) if row else None

    def is_linked(self, person_id: str) -> bool:
        with self._open() as run:
            found = run("SELECT 1 FROM google_accounts WHERE person_id = ?", person_id).fetchone()
        return found is not None

    def has_other_id_key(self, key_check: str) -> bool:
        """Whether an account was linked with another DEPTHMAP_GOOGLE_ID_KEY than this one."""
        other = "SELECT 1 FROM google_accounts WHERE key_check <> ? LIMIT 1"
        with self._open() as run:
            return run(other, key_check).fetchone() is not None

    def add_person(self, person: Person, google_key: str, key_check: str, is_guest: bool) -> bool:
        """A new account, or the guest turned into one. Together with its key, or nobody could
        open it. False when the guest is no longer one."""
        try:
            with self._open() as run:
                if is_guest:
                    changed = run(
                        "UPDATE people SET username = ?"
                        " WHERE id = ? AND username IS NULL AND made_up_name IS NULL",
                        person.username,
                        person.id,
                    ).rowcount
                    if not changed:
                        return False
                    # a guest's token never expires, an account's has to
                    run("DELETE FROM sessions WHERE person_id = ?", person.id)
                else:
                    run(
                        "INSERT INTO people (id, username, invited, created_at)"
                        " VALUES (?, ?, ?, ?)",
                        person.id,
                        person.username,
                        person.invited,
                        person.created_at if self._postgres else in_utc(person.created_at),
                    )
                self._add_key(run, person.id, google_key, key_check)
        except TAKEN:
            raise NameTaken from None
        return True

    def link(self, person_id: str, google_key: str, key_check: str) -> None:
        with self._open() as run:
            self._lock(run, person_id)
            if not run("SELECT 1 FROM people WHERE id = ?", person_id).fetchone():
                raise PersonGone
            self._add_key(run, person_id, google_key, key_check)

    def _add_key(self, run, person_id: str, google_key: str, key_check: str) -> None:
        # without an exception, which would end the transaction on Postgres
        added = run(
            "INSERT INTO google_accounts (google_key, person_id, key_check) VALUES (?, ?, ?)"
            " ON CONFLICT DO NOTHING",
            google_key,
            person_id,
            key_check,
        ).rowcount
        same = "SELECT 1 FROM google_accounts WHERE google_key = ? AND person_id = ?"
        if not added and not run(same, google_key, person_id).fetchone():
            raise GoogleInUse

    def unlink(self, person_id: str, keep_token: str) -> bool:
        """False when the account has no password, so that nobody could open it any more."""
        with self._open() as run:
            self._lock(run, person_id)
            has_password = "SELECT 1 FROM people WHERE id = ? AND password_hash IS NOT NULL"
            if not run(has_password, person_id).fetchone():
                return False
            if run("DELETE FROM google_accounts WHERE person_id = ?", person_id).rowcount:
                # also ends what was opened with the Google account on another device
                run(
                    "DELETE FROM sessions WHERE person_id = ? AND token_hash <> ?",
                    person_id,
                    keep_token,
                )
        return True

    def move_guest(self, guest_id: str, person_id: str) -> None:
        with self._open() as run:
            # an answer that is being stored for the guest waits here, or finds nobody afterwards
            self._lock(run, guest_id, person_id)
            # read again under the lock: in another tab the guest can have become an account
            people = (
                "SELECT COUNT(*) AS found FROM people WHERE"
                " (id = ? AND username IS NULL AND made_up_name IS NULL)"
                " OR (id = ? AND username IS NOT NULL AND role = 'client')"
            )
            if run(people, guest_id, person_id).fetchone()["found"] < 2:
                raise PersonGone
            for table in WRITTEN:
                run(f"UPDATE {table} SET client_id = ? WHERE client_id = ?", person_id, guest_id)
            run(
                "UPDATE people SET invited = ? WHERE id = ? AND EXISTS"
                " (SELECT 1 FROM people AS guest WHERE guest.id = ? AND guest.invited)",
                True,
                person_id,
                guest_id,
            )
            run("DELETE FROM sessions WHERE person_id = ?", guest_id)
            run("DELETE FROM people WHERE id = ?", guest_id)
