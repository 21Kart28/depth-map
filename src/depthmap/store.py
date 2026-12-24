# each class below has a method named list, which hides the builtin inside the class body
# on Python before 3.14; this keeps the annotations from being evaluated there
from __future__ import annotations

from collections import defaultdict
from datetime import UTC
from threading import Lock
from typing import Protocol

from depthmap.config import Settings
from depthmap.db import OldSchemaError
from depthmap.map import ThemeAction
from depthmap.models import DEFAULT_CLIENT_ID, DayCounts, Entry, Feedback, ModelCall, Usage
from depthmap.store_postgres import PostgresRepository
from depthmap.store_sqlite import SQLiteRepository

# OldSchemaError is passed on from db.py so callers get everything about storage from here
__all__ = ["InMemoryRepository", "OldSchemaError", "Repository", "get_repository"]


class Repository(Protocol):
    """Where entries are kept. For one client, list() is newest first, question_history() oldest.

    An entry can be stored with an embedding, the vector retrieval compares entries by, and
    the name of the provider that made it. list_with_embeddings() returns one client's entries
    with a vector from that provider, newest first.
    list_actions() returns one client's theme actions in the order they were added.
    usage() counts clients and entries, and usage_by_day() splits them by UTC day, oldest
    first, with feedback. Both leave out the smoke script's own.
    claim_model_answer() counts one answer against a day's limit and returns False once the
    limit is used up.
    list_model_calls() is newest first.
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

    def list(self, client_id: str = DEFAULT_CLIENT_ID, limit: int | None = 20) -> list[Entry]: ...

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

    def ping(self) -> None: ...


class InMemoryRepository:
    def __init__(self):
        self._entries = []
        self._embeddings = {}
        self._actions = []
        self._feedback = []
        self._model_calls = []
        self._model_use = defaultdict(int)
        self._model_use_lock = Lock()

    def add(
        self,
        entry: Entry,
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
    ) -> Entry:
        self._entries.append(entry)
        if embedding is not None:
            self._embeddings[entry.id] = (embedding_model, list(embedding))
        return entry

    def get(self, entry_id: str) -> Entry | None:
        return next((entry for entry in self._entries if entry.id == entry_id), None)

    def question_history(self, client_id: str) -> list[str]:
        mine = [e for e in self._entries if e.client_id == client_id]
        return [e.question_id for e in sorted(mine, key=lambda e: e.created_at)]

    def list(self, client_id: str = DEFAULT_CLIENT_ID, limit: int | None = 20) -> list[Entry]:
        mine = [e for e in self._entries if e.client_id == client_id]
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
        self._actions.append(action)
        return action

    def list_actions(self, client_id: str) -> list[ThemeAction]:
        return [action for action in self._actions if action.client_id == client_id]

    def add_feedback(self, feedback: Feedback) -> Feedback:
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
        with self._model_use_lock:
            if self._model_use[day] >= limit:
                return False
            self._model_use[day] += 1
            return True

    def add_model_calls(self, calls: list[ModelCall]) -> None:
        self._model_calls.extend(calls)

    def list_model_calls(self, limit: int) -> list[ModelCall]:
        return self._model_calls[::-1][:limit]

    def ping(self) -> None:
        pass


def get_repository(settings: Settings) -> Repository:
    if settings.database_url:
        return PostgresRepository(settings.database_url.get_secret_value())
    return SQLiteRepository(settings.db_path)
