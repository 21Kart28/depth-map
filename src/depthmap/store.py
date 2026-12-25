# each class below has a method named list, which hides the builtin inside the class body
# on Python before 3.14; this keeps the annotations from being evaluated there
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from threading import Lock
from typing import Protocol

from depthmap.config import Settings
from depthmap.db import NameTaken, OldSchemaError, PersonGone
from depthmap.map import ThemeAction
from depthmap.models import (
    DEFAULT_CLIENT_ID,
    NOBODY,
    DayCounts,
    Entry,
    Feedback,
    ModelCall,
    Person,
    Session,
    Usage,
)
from depthmap.store_postgres import PostgresRepository
from depthmap.store_sqlite import SQLiteRepository

# the errors are passed on from db.py so callers get everything about storage from here
__all__ = [
    "InMemoryRepository",
    "NameTaken",
    "OldSchemaError",
    "PersonGone",
    "Repository",
    "get_repository",
]


class Repository(Protocol):
    """Where entries are kept. For one client, list() is newest first, question_history() oldest.

    question_history() leaves out answers to follow-up questions, which are not from the bank.

    An entry can be stored with an embedding, the vector retrieval compares entries by, and
    the name of the provider that made it. list_with_embeddings() returns one client's entries
    with a vector from that provider, newest first.
    list_actions() returns one client's theme actions in the order they were added.
    usage() counts clients and entries, and usage_by_day() splits them by UTC day, oldest
    first, with feedback. Both leave out the smoke script's own.
    claim_model_answer() counts one answer against a day's limit and returns False once the
    limit is used up.
    list_model_calls() is newest first.
    Adding anything for a person who has been deleted raises PersonGone and stores nothing, so an
    answer the model was still reading does not come back after a delete.
    add_person() and upgrade_guest() raise NameTaken. upgrade_guest() ends the guest's tokens, and
    returns False when the person is no longer a guest.
    find_person() goes by the hash of a token and skips one that has expired.
    delete_person() is delete_answers() plus the tokens and the person, in one transaction.
    spending() is what the model calls of a month cost, in dollars, and deleting never lowers it.
    ping() raises if the database cannot be reached.
    """

    def add(
        self,
        entry: Entry,
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
    ) -> Entry: ...

    def get(self, entry_id: str) -> Entry | None: ...

    def question_history(self, client_id: str) -> list[str]: ...

    def list(
        self,
        client_id: str = DEFAULT_CLIENT_ID,
        limit: int | None = 20,
        analyzed: bool = False,
    ) -> list[Entry]: ...

    def list_with_embeddings(
        self, client_id: str, embedding_model: str
    ) -> list[tuple[Entry, list[float]]]: ...

    def add_action(self, action: ThemeAction) -> ThemeAction: ...

    def list_actions(self, client_id: str) -> list[ThemeAction]: ...

    def add_feedback(self, feedback: Feedback) -> Feedback: ...

    def usage(self) -> Usage: ...

    def usage_by_day(self) -> list[DayCounts]: ...

    def claim_model_answer(self, day: str, limit: int) -> bool: ...

    def add_model_calls(self, calls: list[ModelCall]) -> None: ...

    def list_model_calls(self, limit: int) -> list[ModelCall]: ...

    def list_feedback(self, client_id: str) -> list[Feedback]: ...

    def count_entries(self, client_id: str) -> int: ...

    def add_person(self, person: Person) -> None: ...

    def upgrade_guest(self, person: Person) -> bool: ...

    def invite(self, client_id: str) -> None: ...

    def find_account(self, username: str) -> Person | None: ...

    def find_person(self, token_hash: str, now: datetime) -> Person | None: ...

    def add_session(self, session: Session) -> None: ...

    def delete_session(self, token_hash: str) -> None: ...

    def delete_answers(self, client_id: str) -> None: ...

    def delete_person(self, client_id: str) -> None: ...

    def add_spending(self, month: str, dollars: float) -> None: ...

    def spending(self, month: str) -> float: ...

    def ping(self) -> None: ...


class InMemoryRepository:
    def __init__(self):
        self._entries = []
        self._embeddings = {}
        self._actions = []
        self._feedback = []
        self._model_calls = []
        self._model_use = defaultdict(int)
        self._spending = defaultdict(float)
        self._people = {}
        self._sessions = {}
        self._lock = Lock()

    def add(
        self,
        entry: Entry,
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
    ) -> Entry:
        self._check_person(entry.client_id)
        self._entries.append(entry)
        if embedding is not None:
            self._embeddings[entry.id] = (embedding_model, list(embedding))
        return entry

    def get(self, entry_id: str) -> Entry | None:
        return next((entry for entry in self._entries if entry.id == entry_id), None)

    def question_history(self, client_id: str) -> list[str]:
        mine = [e for e in self._entries if e.client_id == client_id and not e.follow_up_to]
        return [e.question_id for e in sorted(mine, key=lambda e: e.created_at)]

    def list(
        self,
        client_id: str = DEFAULT_CLIENT_ID,
        limit: int | None = 20,
        analyzed: bool = False,
    ) -> list[Entry]:
        mine = [e for e in self._entries if e.client_id == client_id]
        if analyzed:
            mine = [e for e in mine if e.analysis is not None]
        # sorted() keeps equal items in the order it got them, so reversing first puts the
        # later insert ahead when two entries share a timestamp
        newest_first = sorted(reversed(mine), key=lambda e: e.created_at, reverse=True)
        return newest_first[:limit]

    def list_with_embeddings(
        self, client_id: str, embedding_model: str
    ) -> list[tuple[Entry, list[float]]]:
        entries = self.list(client_id, limit=None)
        stored = [(e, *self._embeddings[e.id]) for e in entries if e.id in self._embeddings]
        return [(entry, vector) for entry, model, vector in stored if model == embedding_model]

    def add_action(self, action: ThemeAction) -> ThemeAction:
        self._check_person(action.client_id)
        self._actions.append(action)
        return action

    def list_actions(self, client_id: str) -> list[ThemeAction]:
        return [action for action in self._actions if action.client_id == client_id]

    def add_feedback(self, feedback: Feedback) -> Feedback:
        self._check_person(feedback.client_id)
        self._feedback.append(feedback)
        return feedback

    def usage(self) -> Usage:
        clients = [e.client_id for e in self._entries if not e.client_id.startswith("smoke-")]
        return Usage(sessions=len(set(clients)), answers=len(clients))

    def usage_by_day(self) -> list[DayCounts]:
        clients, notes = defaultdict(list), defaultdict(int)
        for item in [*self._entries, *self._feedback]:
            if item.client_id.startswith("smoke-"):
                continue
            day = item.created_at.astimezone(UTC).date().isoformat()
            if isinstance(item, Entry):
                clients[day].append(item.client_id)
            else:
                notes[day] += 1
        return [
            DayCounts(
                day=day,
                sessions=len(set(clients[day])),
                answers=len(clients[day]),
                feedback=notes[day],
            )
            for day in sorted({*clients, *notes})
        ]

    def claim_model_answer(self, day: str, limit: int) -> bool:
        with self._lock:
            if self._model_use[day] >= limit:
                return False
            self._model_use[day] += 1
            return True

    def add_model_calls(self, calls: list[ModelCall]) -> None:
        for call in calls:
            self._check_person(call.client_id)
        self._model_calls.extend(calls)

    def list_model_calls(self, limit: int) -> list[ModelCall]:
        return self._model_calls[::-1][:limit]

    def list_feedback(self, client_id: str) -> list[Feedback]:
        return [note for note in self._feedback if note.client_id == client_id]

    def count_entries(self, client_id: str) -> int:
        return len(self.list(client_id, limit=None))

    def _check_person(self, client_id: str) -> None:
        if client_id not in (DEFAULT_CLIENT_ID, NOBODY, *self._people):
            raise PersonGone

    def add_person(self, person: Person) -> None:
        with self._lock:
            if person.username and self.find_account(person.username):
                raise NameTaken
            self._people[person.id] = person

    def upgrade_guest(self, person: Person) -> bool:
        with self._lock:
            if self.find_account(person.username):
                raise NameTaken
            guest = self._people.get(person.id)
            if guest is None or guest.username:
                return False
            # the code can come in while the password is being hashed
            invited = guest.invited or person.invited
            self._people[person.id] = person.model_copy(update={"invited": invited})
            self._end_sessions(person.id)
            return True

    def invite(self, client_id: str) -> None:
        with self._lock:
            # someone who deleted themselves meanwhile is not made again
            if person := self._people.get(client_id):
                self._people[client_id] = person.model_copy(update={"invited": True})

    def find_account(self, username: str) -> Person | None:
        return next((p for p in self._people.values() if p.username == username), None)

    def find_person(self, token_hash: str, now: datetime) -> Person | None:
        session = self._sessions.get(token_hash)
        if session is None or (session.expires_at and session.expires_at <= now):
            return None
        return self._people[session.person_id]

    def add_session(self, session: Session) -> None:
        self._sessions[session.token_hash] = session

    def delete_session(self, token_hash: str) -> None:
        self._sessions.pop(token_hash, None)

    def _end_sessions(self, person_id: str) -> None:
        self._sessions = {k: s for k, s in self._sessions.items() if s.person_id != person_id}

    def delete_answers(self, client_id: str) -> None:
        for entry in self.list(client_id, limit=None):
            self._embeddings.pop(entry.id, None)
        for rows in (self._entries, self._actions, self._feedback, self._model_calls):
            rows[:] = [row for row in rows if row.client_id != client_id]

    def delete_person(self, client_id: str) -> None:
        self._end_sessions(client_id)
        self._people.pop(client_id, None)
        self.delete_answers(client_id)

    def add_spending(self, month: str, dollars: float) -> None:
        with self._lock:
            self._spending[month] += dollars

    def spending(self, month: str) -> float:
        return self._spending[month]

    def ping(self) -> None:
        pass


def get_repository(settings: Settings) -> Repository:
    if settings.database_url:
        return PostgresRepository(settings.database_url.get_secret_value())
    return SQLiteRepository(settings.db_path)
