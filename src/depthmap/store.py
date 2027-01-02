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
from depthmap.sharing import EndedBy, EndedShare, Invitation, Share, View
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
    first, with feedback. Both leave out the smoke script's own and the made-up people's.
    claim_model_answer() counts one answer against a day's limit and returns False once the
    limit is used up.
    list_model_calls() is newest first.
    Adding anything for a person who has been deleted raises PersonGone and stores nothing, so an
    answer the model was still reading does not come back after a delete. add() raises
    AnswersDeleted when only the answers were deleted, and QuestionGone when a follow-up's entry is
    gone. A flagged entry is stored even then, because the fixed reply says it is saved.
    add_person() and upgrade_guest() raise NameTaken. upgrade_guest() ends the guest's tokens, and
    returns False when the person is no longer a guest, or is made up.
    find_person() goes by the hash of a token and skips one that has expired.
    delete_entry() takes the entry's follow-ups too, and does nothing for someone else's entry.
    delete_answers() takes the person's shares and the log of who looked at their Map too. The
    therapists of those shares are told that they have ended.
    delete_person() takes all of that, the tokens, the person, the shares they held as a therapist
    and what was left of ended ones, in one transaction. Nobody is told.
    rename() sets the name other people see.
    list_shares() is what one client shares, oldest first.
    list_clients() is the shares one therapist holds, oldest first.
    find_invitation() goes by the hash of a code.
    accept_invitation() trades an invitation for a share and returns False when it is gone. An
    older share between the same two people is deleted, and so is the note that one has ended.
    release_answer() lets a share's therapist see one answer, or takes that back. The answers a
    share shows one by one are in Share.released.
    sort_answer() stores the themes a client gave an answer, or None for the ones of its analysis,
    and takes the sharing of some answers back in the same transaction.
    set_sessions() stores what the therapist typed on a share: both dates and what was agreed. A
    line for the session from before the last one goes, and so does the note that one was held back.
    set_agenda() stores a line that the risk check let pass, and returns False when the share is
    gone. hold_agenda_back() is for one it did not: it takes the line before it away and keeps only
    when that was.
    end_share() deletes a share and what is in it, and keeps who ended it and when. It returns False
    when the share is gone already.
    list_ended() is the ended shares of a client or a therapist, oldest first, and forget_ended()
    deletes everyone's from before a time.
    view_share() returns a share only to the therapist who holds it, and writes the row in the
    log in the same transaction, so nothing is read that is not in the log. With opened_since, an
    opening from after that time is still the same one and gets no second row.
    list_views() is the log of one client's page, newest first.
    add_made_up() stores one set of made-up people in one transaction.
    delete_made_up() deletes the made-up people from before a time with everything of theirs, and
    returns how many made-up therapists are left.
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

    def rename(self, person_id: str, name: str) -> None: ...

    def add_invitation(self, invitation: Invitation) -> None: ...

    def list_invitations(self, therapist_id: str) -> list[Invitation]: ...

    def find_invitation(self, code_hash: str) -> Invitation | None: ...

    def delete_invitation(self, therapist_id: str, invitation_id: str) -> bool: ...

    def accept_invitation(self, invitation_id: str, share: Share) -> bool: ...

    def list_shares(self, client_id: str) -> list[Share]: ...

    def list_clients(self, therapist_id: str) -> list[Share]: ...

    def set_share_themes(self, share_id: str, themes: list[str]) -> None: ...

    def release_answer(self, share_id: str, entry_id: str, released: bool) -> None: ...

    def sort_answer(
        self, entry_id: str, themes: list[str] | None, taken_back: list[tuple[str, str]]
    ) -> None: ...

    def set_sessions(self, share: Share) -> None: ...

    def set_agenda(self, share_id: str, agenda: str | None, now: datetime) -> bool: ...

    def hold_agenda_back(self, share_id: str, now: datetime) -> None: ...

    def end_share(self, share_id: str, ended_by: EndedBy, now: datetime) -> bool: ...

    def list_ended(self, person_id: str) -> list[EndedShare]: ...

    def forget_ended(self, before: datetime) -> None: ...

    def view_share(
        self,
        share_id: str,
        therapist_id: str,
        now: datetime,
        opened_since: datetime | None = None,
    ) -> Share | None: ...

    def list_views(self, client_id: str, limit: int | None) -> list[View]: ...

    def add_made_up(
        self,
        people: list[Person],
        sessions: list[Session],
        entries: list[Entry],
        actions: list[ThemeAction],
        shares: list[Share],
    ) -> None: ...

    def delete_made_up(self, before: datetime) -> int: ...

    def add_spending(self, month: str, dollars: float) -> None: ...

    def spending(self, month: str) -> float: ...

    def ping(self) -> None: ...


def get_repository(settings: Settings) -> Repository:
    if settings.database_url:
        return PostgresRepository(settings.database_url.get_secret_value())
    return SQLiteRepository(settings.db_path)
