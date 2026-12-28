# each class below has a method named list, which hides the builtin inside the class body
# on Python before 3.14; this keeps the annotations from being evaluated there
from __future__ import annotations

from datetime import datetime
from typing import Protocol

from depthmap.config import Settings
from depthmap.db import AnswersDeleted, NameTaken, OldSchemaError, PersonGone, QuestionGone
from depthmap.map import ThemeAction
from depthmap.models import (
    DEFAULT_CLIENT_ID,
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
    "AnswersDeleted",
    "NameTaken",
    "OldSchemaError",
    "PersonGone",
    "QuestionGone",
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
    answer the model was still reading does not come back after a delete. add() raises
    AnswersDeleted when only the answers were deleted, and QuestionGone when a follow-up's entry is
    gone. A flagged entry is stored even then, because the fixed reply says it is saved.
    add_person() and upgrade_guest() raise NameTaken. upgrade_guest() ends the guest's tokens, and
    returns False when the person is no longer a guest.
    find_person() goes by the hash of a token and skips one that has expired.
    delete_entry() takes the entry's follow-ups too, and does nothing for someone else's entry.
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

    def delete_entry(self, client_id: str, entry_id: str) -> None: ...

    def delete_answers(self, client_id: str) -> None: ...

    def delete_person(self, client_id: str) -> None: ...

    def add_spending(self, month: str, dollars: float) -> None: ...

    def spending(self, month: str) -> float: ...

    def ping(self) -> None: ...


def get_repository(settings: Settings) -> Repository:
    if settings.database_url:
        return PostgresRepository(settings.database_url.get_secret_value())
    return SQLiteRepository(settings.db_path)
