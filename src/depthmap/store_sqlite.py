# the class below has a method named list, which hides the builtin inside the class body
# on Python before 3.14; this keeps the annotations from being evaluated there
from __future__ import annotations

import json
import sqlite3
from array import array
from contextlib import closing
from datetime import UTC, datetime

from depthmap.db import AnswersDeleted, NameTaken, PersonGone, QuestionGone, connect
from depthmap.map import ThemeAction
from depthmap.models import (
    DEFAULT_CLIENT_ID,
    NOBODY,
    Analysis,
    DayCounts,
    Entry,
    Feedback,
    ModelCall,
    Person,
    RiskResult,
    Session,
    Usage,
)
from depthmap.sharing import EndedBy, EndedShare, Invitation, Share, View

SELECT_ENTRY = """
SELECT e.id, e.client_id, e.question_id, e.question_text, e.response, e.created_at,
       e.prompt_version, e.codebook_version, e.provider, e.follow_up_to, e.embedding,
       e.risk, e.own_themes, a.payload
FROM entries e LEFT JOIN analyses a ON a.entry_id = e.id
"""

# the smoke script's guests and the made-up people of the example are not use of the app
NOT_COUNTED = (
    "client_id LIKE 'smoke-%'"
    " OR client_id IN (SELECT id FROM people WHERE made_up_name IS NOT NULL)"
)

USAGE_BY_DAY = f"""
SELECT substr(created_at, 1, 10) AS day,
       COUNT(DISTINCT answered_by) AS sessions,
       COUNT(answered_by) AS answers,
       COUNT(*) - COUNT(answered_by) AS feedback
FROM (
    SELECT created_at, client_id, client_id AS answered_by FROM entries
    UNION ALL
    SELECT created_at, client_id, NULL FROM feedback
) AS sent
WHERE NOT ({NOT_COUNTED})
GROUP BY day ORDER BY day
"""


# one statement, so two requests at the same moment cannot both take the last place; it returns
# no row when the limit is used up
CLAIM_MODEL_ANSWER = """
INSERT INTO model_use (day, answers) VALUES (?, 1)
ON CONFLICT (day) DO UPDATE SET answers = model_use.answers + 1 WHERE model_use.answers < ?
RETURNING answers
"""


ADD_MODEL_CALL = """
INSERT INTO model_calls
    (answer_id, client_id, step, model, created_at, seconds, input_tokens, output_tokens,
     outcome)
VALUES (:answer_id, :client_id, :step, :model, :created_at, :seconds,
        :input_tokens, :output_tokens, :outcome)
"""

ADD_ENTRY = """
INSERT INTO entries
    (id, client_id, question_id, question_text, response, created_at, prompt_version,
     codebook_version, provider, embedding, embedding_model, risk, follow_up_to)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""
ADD_ANALYSIS = "INSERT INTO analyses (entry_id, payload) VALUES (?, ?)"
ADD_ACTION = (
    "INSERT INTO theme_actions (client_id, theme_id, action, payload, created_at)"
    " VALUES (?, ?, ?, ?, ?)"
)
ADD_PERSON = (
    "INSERT INTO people"
    " (id, username, password_hash, invited, created_at, role, made_up_name, name)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
ADD_SESSION = "INSERT INTO sessions (token_hash, person_id, expires_at) VALUES (?, ?, ?)"
ADD_INVITATION = (
    "INSERT INTO invitations (id, therapist_id, code_hash, emergency, created_at)"
    " VALUES (?, ?, ?, ?, ?)"
)
ADD_SHARE = (
    "INSERT INTO shares (id, client_id, therapist_id, themes, emergency, consent_version,"
    " created_at, last_session_on, next_session_on, agreed, agreed_at, agenda, agenda_at)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
RELEASE = "INSERT INTO released_answers (share_id, entry_id) VALUES (?, ?) ON CONFLICT DO NOTHING"
TAKE_BACK = "DELETE FROM released_answers WHERE share_id = ? AND entry_id = ?"
# a line for the session that has been goes with the new date, and so does the note that one was
# held back. Without a date the comparison is NULL, and both stay
SET_SESSIONS = """
UPDATE shares SET last_session_on = ?, next_session_on = ?, agreed = ?, agreed_at = ?,
    agenda = CASE WHEN agenda_at < ? THEN NULL ELSE agenda END,
    agenda_at = CASE WHEN agenda_at < ? THEN NULL ELSE agenda_at END,
    unsent_agenda_at = CASE WHEN unsent_agenda_at < ? THEN NULL ELSE unsent_agenda_at END
WHERE id = ?
"""
ADD_VIEW = (
    "INSERT INTO share_views (client_id, therapist_id, therapist_name, themes, created_at)"
    " VALUES (?, ?, ?, ?, ?)"
)

# the names come from the people table, so they are never out of date
SELECT_SHARE = """
SELECT s.*, (SELECT json_group_array(r.entry_id) FROM released_answers r WHERE r.share_id = s.id)
           AS released,
       COALESCE(p.name, p.made_up_name, p.username) AS client_name,
       p.made_up_name IS NOT NULL AS client_made_up,
       COALESCE(t.name, t.made_up_name, t.username) AS therapist_name
FROM shares s JOIN people p ON p.id = s.client_id JOIN people t ON t.id = s.therapist_id
"""
SELECT_INVITATION = """
SELECT i.*, COALESCE(t.name, t.made_up_name, t.username) AS therapist_name,
       t.made_up_name IS NOT NULL AS therapist_made_up
FROM invitations i JOIN people t ON t.id = i.therapist_id
"""

NEWEST_MODEL_CALLS = """
SELECT answer_id, client_id, step, model, created_at, seconds, input_tokens, output_tokens,
       outcome
FROM model_calls ORDER BY id DESC LIMIT ?
"""


# what stays of the shares someone ends, in place of the rows themselves
END = """
INSERT INTO ended_shares (id, client_id, therapist_id, ended_by, ended_at)
SELECT id, client_id, therapist_id, ?, ? FROM shares"""
END_ONE = f"{END} WHERE id = ?"
# one of them can be ending at the same moment
END_ALL = f"{END} WHERE client_id = ? ON CONFLICT DO NOTHING"
SELECT_ENDED = """
SELECT e.*, COALESCE(p.name, p.made_up_name, p.username) AS client_name,
       p.made_up_name IS NOT NULL AS client_made_up,
       COALESCE(t.name, t.made_up_name, t.username) AS therapist_name
FROM ended_shares e JOIN people p ON p.id = e.client_id JOIN people t ON t.id = e.therapist_id
"""


def check_person(db, client_id: str, written_at: datetime | None = None) -> None:
    # called after the insert: by then this connection holds sqlite's one write lock, so nobody can
    # be deleted between this look and the commit. Raising undoes the insert
    if client_id in (DEFAULT_CLIENT_ID, NOBODY):
        return
    found = db.execute(
        "SELECT answers_deleted_at FROM people WHERE id = ?", (client_id,)
    ).fetchone()
    if not found:
        raise PersonGone
    deleted_at = found["answers_deleted_at"]
    if written_at and deleted_at and in_utc(written_at) <= deleted_at:
        raise AnswersDeleted


# the answers of one person and everything made from them. analyses points at entries, so it is
# emptied first; the vectors are a column of entries
DELETE_ANSWERS = (
    "DELETE FROM analyses WHERE entry_id IN (SELECT id FROM entries WHERE client_id = ?)",
    "DELETE FROM entries WHERE client_id = ?",
    "DELETE FROM theme_actions WHERE client_id = ?",
    "DELETE FROM feedback WHERE client_id = ?",
    "DELETE FROM model_calls WHERE client_id = ?",
    # what a therapist could read came from the answers, and so did the log of who read it
    "DELETE FROM shares WHERE client_id = ?",
    "DELETE FROM share_views WHERE client_id = ?",
)
# the person goes before their answers, which check_person() relies on. A row in someone else's
# view log that names this person as the therapist stays
DELETE_PERSON = (
    "DELETE FROM sessions WHERE person_id = ?",
    "DELETE FROM people WHERE id = ?",
    *DELETE_ANSWERS,
    "DELETE FROM shares WHERE therapist_id = ?",
    # after the shares: someone ending one right now has written here once those are free
    "DELETE FROM ended_shares WHERE client_id = ?",
    "DELETE FROM ended_shares WHERE therapist_id = ?",
    "DELETE FROM invitations WHERE therapist_id = ?",
)

# one entry and its follow-ups, whose questions were made from it
THREAD = """(
    WITH RECURSIVE thread (id) AS (
        SELECT id FROM entries WHERE id = :id AND client_id = :client_id
        UNION
        SELECT e.id FROM entries e JOIN thread ON e.follow_up_to = thread.id
        WHERE e.client_id = :client_id
    )
    SELECT id FROM thread
)"""
DELETE_ENTRY = (
    f"DELETE FROM analyses WHERE entry_id IN {THREAD}",
    f"DELETE FROM model_calls WHERE client_id = :client_id AND answer_id IN {THREAD}",
    f"DELETE FROM entries WHERE id IN {THREAD}",
)


def in_utc(time: datetime) -> str:
    # one fixed format in UTC, so sorting the text sorts by time
    return time.astimezone(UTC).isoformat(timespec="microseconds")


def entry_values(
    entry: Entry, embedding: list[float] | None = None, embedding_model: str | None = None
) -> tuple:
    return (
        entry.id,
        entry.client_id,
        entry.question_id,
        entry.question_text,
        entry.response,
        in_utc(entry.created_at),
        entry.prompt_version,
        entry.codebook_version,
        entry.provider,
        # packed as float32, 4 bytes per number
        None if embedding is None else array("f", embedding).tobytes(),
        embedding_model,
        entry.risk.model_dump_json() if entry.risk else None,
        entry.follow_up_to,
    )


def action_values(action: ThemeAction) -> tuple:
    return (
        action.client_id,
        action.theme_id,
        action.action,
        json.dumps(action.payload),
        in_utc(action.created_at),
    )


def person_values(person: Person) -> tuple:
    return (
        person.id,
        person.username,
        person.password_hash,
        person.invited,
        in_utc(person.created_at),
        person.role,
        person.made_up_name,
        person.name,
    )


def session_values(session: Session) -> tuple:
    return (
        session.token_hash,
        session.person_id,
        in_utc(session.expires_at) if session.expires_at else None,
    )


def invitation_values(invitation: Invitation) -> tuple:
    return (
        invitation.id,
        invitation.therapist_id,
        invitation.code_hash,
        invitation.emergency,
        in_utc(invitation.created_at),
    )


def share_values(share: Share) -> tuple:
    return (
        share.id,
        share.client_id,
        share.therapist_id,
        json.dumps(share.themes),
        share.emergency,
        share.consent_version,
        in_utc(share.created_at),
        share.last_session_on and share.last_session_on.isoformat(),
        share.next_session_on and share.next_session_on.isoformat(),
        share.agreed,
        share.agreed_at and in_utc(share.agreed_at),
        share.agenda,
        share.agenda_at and in_utc(share.agenda_at),
    )


def to_share(row) -> Share:
    return Share(
        **dict(row) | {"themes": json.loads(row["themes"]), "released": json.loads(row["released"])}
    )


def to_entry(row) -> Entry:
    fields = dict(row)
    del fields["embedding"]
    # a flagged entry has no analyses row, and an entry from before the risk check has no risk
    payload, risk, own = (fields.pop(name) for name in ("payload", "risk", "own_themes"))
    return Entry(
        own_themes=json.loads(own) if own else None,
        analysis=Analysis.model_validate_json(payload) if payload else None,
        risk=RiskResult.model_validate_json(risk) if risk else None,
        **fields,
    )


class SQLiteRepository:
    def __init__(self, path: str):
        self.path = path

    def add(
        self,
        entry: Entry,
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
    ) -> Entry:
        # a connection per call: the API runs each request in a worker thread and a sqlite3
        # connection belongs to the thread that opened it
        with closing(connect(self.path)) as db, db:
            db.execute(ADD_ENTRY, entry_values(entry, embedding, embedding_model))
            if entry.analysis is not None:
                db.execute(ADD_ANALYSIS, (entry.id, entry.analysis.model_dump_json()))
            # the fixed reply says a flagged entry is saved, so a delete meanwhile does not stop it
            check_person(db, entry.client_id, entry.created_at if entry.analysis else None)
            if entry.analysis and entry.follow_up_to:
                asked = "SELECT 1 FROM entries WHERE id = ?"
                if not db.execute(asked, (entry.follow_up_to,)).fetchone():
                    raise QuestionGone
        return entry

    def get(self, entry_id: str) -> Entry | None:
        with closing(connect(self.path)) as db:
            row = db.execute(SELECT_ENTRY + "WHERE e.id = ?", (entry_id,)).fetchone()
        return to_entry(row) if row else None

    def question_history(self, client_id: str) -> list[str]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                "SELECT question_id FROM entries WHERE client_id = ?"
                " AND follow_up_to IS NULL ORDER BY created_at, rowid",
                (client_id,),
            ).fetchall()
        return [row["question_id"] for row in rows]

    def list(
        self,
        client_id: str = DEFAULT_CLIENT_ID,
        limit: int | None = 20,
        analyzed: bool = False,
    ) -> list[Entry]:
        where = "WHERE e.client_id = ? " + ("AND a.payload IS NOT NULL " if analyzed else "")
        with closing(connect(self.path)) as db:
            rows = db.execute(
                SELECT_ENTRY + where + "ORDER BY e.created_at DESC, e.rowid DESC LIMIT ?",
                # sqlite rejects NULL as a limit but reads a negative one as no limit
                (client_id, -1 if limit is None else limit),
            ).fetchall()
        return [to_entry(row) for row in rows]

    def list_with_embeddings(
        self, client_id: str, embedding_model: str
    ) -> list[tuple[Entry, list[float]]]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                SELECT_ENTRY
                + "WHERE e.client_id = ? AND e.embedding_model = ?"
                + " ORDER BY e.created_at DESC, e.rowid DESC",
                (client_id, embedding_model),
            ).fetchall()
        return [(to_entry(row), array("f", row["embedding"]).tolist()) for row in rows]

    def add_action(self, action: ThemeAction) -> ThemeAction:
        with closing(connect(self.path)) as db, db:
            db.execute(ADD_ACTION, action_values(action))
            check_person(db, action.client_id)
        return action

    def list_actions(self, client_id: str) -> list[ThemeAction]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                "SELECT client_id, theme_id, action, payload, created_at FROM theme_actions"
                " WHERE client_id = ? ORDER BY id",
                (client_id,),
            ).fetchall()
        return [ThemeAction(**dict(row) | {"payload": json.loads(row["payload"])}) for row in rows]

    def add_feedback(self, feedback: Feedback) -> Feedback:
        with closing(connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO feedback (client_id, text, created_at) VALUES (?, ?, ?)",
                (
                    feedback.client_id,
                    feedback.text,
                    in_utc(feedback.created_at),
                ),
            )
            check_person(db, feedback.client_id)
        return feedback

    def usage(self) -> Usage:
        with closing(connect(self.path)) as db:
            row = db.execute(
                "SELECT COUNT(DISTINCT client_id) AS sessions, COUNT(*) AS answers"
                f" FROM entries WHERE NOT ({NOT_COUNTED})"
            ).fetchone()
        return Usage(**row)

    def usage_by_day(self) -> list[DayCounts]:
        with closing(connect(self.path)) as db:
            rows = db.execute(USAGE_BY_DAY).fetchall()
        return [DayCounts(**row) for row in rows]

    def claim_model_answer(self, day: str, limit: int) -> bool:
        with closing(connect(self.path)) as db, db:
            return db.execute(CLAIM_MODEL_ANSWER, (day, limit)).fetchone() is not None

    def add_model_calls(self, calls: list[ModelCall]) -> None:
        with closing(connect(self.path)) as db, db:
            db.executemany(ADD_MODEL_CALL, [call.model_dump(mode="json") for call in calls])
            for client_id in {call.client_id for call in calls}:
                check_person(db, client_id)

    def list_model_calls(self, limit: int) -> list[ModelCall]:
        with closing(connect(self.path)) as db:
            rows = db.execute(NEWEST_MODEL_CALLS, (limit,)).fetchall()
        return [ModelCall(**row) for row in rows]

    def list_feedback(self, client_id: str) -> list[Feedback]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                "SELECT client_id, text, created_at FROM feedback WHERE client_id = ? ORDER BY id",
                (client_id,),
            ).fetchall()
        return [Feedback(**row) for row in rows]

    def count_entries(self, client_id: str) -> int:
        with closing(connect(self.path)) as db:
            row = db.execute(
                "SELECT COUNT(*) AS answers FROM entries WHERE client_id = ?", (client_id,)
            ).fetchone()
        return row["answers"]

    def add_person(self, person: Person) -> None:
        try:
            with closing(connect(self.path)) as db, db:
                db.execute(ADD_PERSON, person_values(person))
        except sqlite3.IntegrityError:
            # from None: postgres writes the name into its message
            raise NameTaken from None

    def upgrade_guest(self, person: Person) -> bool:
        try:
            with closing(connect(self.path)) as db, db:
                changed = db.execute(
                    "UPDATE people SET username = ?, password_hash = ?, invited = invited OR ?,"
                    " role = ?, name = ?"
                    " WHERE id = ? AND username IS NULL AND made_up_name IS NULL",
                    (
                        person.username,
                        person.password_hash,
                        person.invited,
                        person.role,
                        person.name,
                        person.id,
                    ),
                ).rowcount
                if changed:
                    # a guest's token never expires, an account's has to
                    db.execute("DELETE FROM sessions WHERE person_id = ?", (person.id,))
        except sqlite3.IntegrityError:
            raise NameTaken from None
        return bool(changed)

    def invite(self, client_id: str) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE people SET invited = 1 WHERE id = ?", (client_id,))

    def rename(self, person_id: str, name: str) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE people SET name = ? WHERE id = ?", (name, person_id))

    def find_account(self, username: str) -> Person | None:
        with closing(connect(self.path)) as db:
            row = db.execute("SELECT * FROM people WHERE username = ?", (username,)).fetchone()
        return Person(**row) if row else None

    def find_person(self, token_hash: str, now: datetime) -> Person | None:
        with closing(connect(self.path)) as db:
            row = db.execute(
                "SELECT people.* FROM sessions JOIN people ON people.id = person_id"
                " WHERE token_hash = ? AND (expires_at IS NULL OR expires_at > ?)",
                (token_hash, in_utc(now)),
            ).fetchone()
        return Person(**row) if row else None

    def add_session(self, session: Session) -> None:
        try:
            with closing(connect(self.path)) as db, db:
                db.execute(
                    "DELETE FROM sessions WHERE person_id = ? AND expires_at < ?",
                    (session.person_id, in_utc(datetime.now(UTC))),
                )
                db.execute(ADD_SESSION, session_values(session))
        except sqlite3.IntegrityError:
            raise PersonGone from None

    def delete_session(self, token_hash: str) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))

    def delete_entry(self, client_id: str, entry_id: str) -> None:
        with closing(connect(self.path)) as db, db:
            for statement in DELETE_ENTRY:
                db.execute(statement, {"id": entry_id, "client_id": client_id})

    def delete_answers(self, client_id: str) -> None:
        now = datetime.now(UTC)
        with closing(connect(self.path)) as db, db:
            # first, so an answer being stored either is there to delete or finds this date
            db.execute(
                "UPDATE people SET answers_deleted_at = ?, was_client = 0 WHERE id = ?",
                (in_utc(now), client_id),
            )
            # without answers nothing is shared, and the therapists are told that it has ended
            db.execute(END_ALL, ("client", in_utc(now), client_id))
            for statement in DELETE_ANSWERS:
                db.execute(statement, (client_id,))

    def delete_person(self, client_id: str) -> None:
        with closing(connect(self.path)) as db, db:
            for statement in DELETE_PERSON:
                db.execute(statement, (client_id,))

    def add_invitation(self, invitation: Invitation) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute(ADD_INVITATION, invitation_values(invitation))
            check_person(db, invitation.therapist_id)

    def list_invitations(self, therapist_id: str) -> list[Invitation]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                SELECT_INVITATION + "WHERE i.therapist_id = ? ORDER BY i.created_at, i.id",
                (therapist_id,),
            ).fetchall()
        return [Invitation(**row) for row in rows]

    def find_invitation(self, code_hash: str) -> Invitation | None:
        with closing(connect(self.path)) as db:
            row = db.execute(SELECT_INVITATION + "WHERE i.code_hash = ?", (code_hash,)).fetchone()
        return Invitation(**row) if row else None

    def delete_invitation(self, therapist_id: str, invitation_id: str) -> bool:
        with closing(connect(self.path)) as db, db:
            deleted = db.execute(
                "DELETE FROM invitations WHERE id = ? AND therapist_id = ?",
                (invitation_id, therapist_id),
            ).rowcount
        return bool(deleted)

    def accept_invitation(self, invitation_id: str, share: Share) -> bool:
        with closing(connect(self.path)) as db, db:
            # the delete lets one of two requests with the same code through
            used = db.execute("DELETE FROM invitations WHERE id = ?", (invitation_id,)).rowcount
            if not used:
                return False
            # a new invitation from the same therapist starts again with nothing shared
            db.execute(
                "DELETE FROM shares WHERE client_id = ? AND therapist_id = ?",
                (share.client_id, share.therapist_id),
            )
            db.execute(
                "DELETE FROM ended_shares WHERE client_id = ? AND therapist_id = ?",
                (share.client_id, share.therapist_id),
            )
            db.execute(ADD_SHARE, share_values(share))
            check_person(db, share.client_id)
            check_person(db, share.therapist_id)
            db.execute("UPDATE people SET was_client = 1 WHERE id = ?", (share.client_id,))
        return True

    def list_shares(self, client_id: str) -> list[Share]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                SELECT_SHARE + "WHERE s.client_id = ? ORDER BY s.created_at, s.id", (client_id,)
            ).fetchall()
        return [to_share(row) for row in rows]

    def list_clients(self, therapist_id: str) -> list[Share]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                SELECT_SHARE + "WHERE s.therapist_id = ? ORDER BY s.created_at, s.id",
                (therapist_id,),
            ).fetchall()
        return [to_share(row) for row in rows]

    def set_share_themes(self, share_id: str, themes: list[str]) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE shares SET themes = ? WHERE id = ?", (json.dumps(themes), share_id))

    def release_answer(self, share_id: str, entry_id: str, released: bool) -> None:
        with closing(connect(self.path)) as db, db:
            if not released:
                db.execute(TAKE_BACK, (share_id, entry_id))
                return
            # takes the write lock now, so neither can be deleted between this look and the commit
            db.execute("BEGIN IMMEDIATE")
            written = db.execute("SELECT 1 FROM entries WHERE id = ?", (entry_id,)).fetchone()
            kept = db.execute("SELECT 1 FROM shares WHERE id = ?", (share_id,))
            # either can have been deleted since the caller looked
            if written and kept.fetchone():
                db.execute(RELEASE, (share_id, entry_id))

    def sort_answer(
        self, entry_id: str, themes: list[str] | None, taken_back: list[tuple[str, str]]
    ) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute(
                "UPDATE entries SET own_themes = ? WHERE id = ?",
                (None if themes is None else json.dumps(themes), entry_id),
            )
            for share_id, answer_id in taken_back:
                db.execute(TAKE_BACK, (share_id, answer_id))

    def set_sessions(self, share: Share) -> None:
        # the start of that day: a line from the day itself can have been written after the session
        session = share.last_session_on and share.last_session_on.isoformat()
        with closing(connect(self.path)) as db, db:
            db.execute(
                SET_SESSIONS,
                (
                    share.last_session_on and share.last_session_on.isoformat(),
                    share.next_session_on and share.next_session_on.isoformat(),
                    share.agreed,
                    share.agreed_at and in_utc(share.agreed_at),
                    *[session] * 3,
                    share.id,
                ),
            )

    def set_agenda(self, share_id: str, agenda: str | None, now: datetime) -> bool:
        with closing(connect(self.path)) as db, db:
            changed = db.execute(
                "UPDATE shares SET agenda = ?, agenda_at = ?, unsent_agenda_at = NULL WHERE id = ?",
                (agenda, agenda and in_utc(now), share_id),
            ).rowcount
        return bool(changed)

    def hold_agenda_back(self, share_id: str, now: datetime) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute(
                "UPDATE shares SET agenda = NULL, agenda_at = NULL, unsent_agenda_at = ?"
                " WHERE id = ?",
                (in_utc(now), share_id),
            )

    def end_share(self, share_id: str, ended_by: EndedBy, now: datetime) -> bool:
        with closing(connect(self.path)) as db, db:
            # the insert takes sqlite's one write lock, and finds nothing when it has ended already
            if not db.execute(END_ONE, (ended_by, in_utc(now), share_id)).rowcount:
                return False
            db.execute("DELETE FROM shares WHERE id = ?", (share_id,))
        return True

    def list_ended(self, person_id: str) -> list[EndedShare]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                SELECT_ENDED + "WHERE e.client_id = ? OR e.therapist_id = ? ORDER BY e.ended_at",
                (person_id, person_id),
            ).fetchall()
        return [EndedShare(**row) for row in rows]

    def forget_ended(self, before: datetime) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute("DELETE FROM ended_shares WHERE ended_at < ?", (in_utc(before),))

    def view_share(
        self,
        share_id: str,
        therapist_id: str,
        now: datetime,
        opened_since: datetime | None = None,
    ) -> Share | None:
        with closing(connect(self.path)) as db, db:
            # takes the write lock now, so the share that is read is the one that is logged
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                SELECT_SHARE + "WHERE s.id = ? AND s.therapist_id = ?", (share_id, therapist_id)
            ).fetchone()
            if not row:
                return None
            share = to_share(row)
            opening = db.execute(
                "SELECT id, themes FROM share_views"
                " WHERE client_id = ? AND therapist_id = ? AND created_at > ?"
                " ORDER BY id DESC LIMIT 1",
                (share.client_id, therapist_id, opened_since and in_utc(opened_since)),
            ).fetchone()
            if opening:
                # what was shared since then is read in this opening too
                themes = list(dict.fromkeys(json.loads(opening["themes"]) + share.themes))
                db.execute(
                    "UPDATE share_views SET themes = ? WHERE id = ?",
                    (json.dumps(themes), opening["id"]),
                )
            else:
                db.execute(
                    ADD_VIEW,
                    (
                        share.client_id,
                        therapist_id,
                        share.therapist_name,
                        json.dumps(share.themes),
                        in_utc(now),
                    ),
                )
        return share

    def list_views(self, client_id: str, limit: int | None) -> list[View]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                "SELECT client_id, therapist_id, therapist_name, themes, created_at"
                " FROM share_views WHERE client_id = ? ORDER BY id DESC LIMIT ?",
                (client_id, -1 if limit is None else limit),
            ).fetchall()
        return [View(**dict(row) | {"themes": json.loads(row["themes"])}) for row in rows]

    def add_made_up(
        self,
        people: list[Person],
        sessions: list[Session],
        entries: list[Entry],
        actions: list[ThemeAction],
        shares: list[Share],
    ) -> None:
        with closing(connect(self.path)) as db, db:
            db.executemany(ADD_PERSON, [person_values(person) for person in people])
            db.executemany(ADD_SESSION, [session_values(session) for session in sessions])
            db.executemany(ADD_ENTRY, [entry_values(entry) for entry in entries])
            db.executemany(
                ADD_ANALYSIS, [(entry.id, entry.analysis.model_dump_json()) for entry in entries]
            )
            db.executemany(ADD_ACTION, [action_values(action) for action in actions])
            db.executemany(ADD_SHARE, [share_values(share) for share in shares])
            db.executemany(
                RELEASE,
                [(share.id, entry_id) for share in shares for entry_id in share.released],
            )

    def delete_made_up(self, before: datetime) -> int:
        with closing(connect(self.path)) as db, db:
            old = db.execute(
                "SELECT id FROM people WHERE made_up_name IS NOT NULL AND created_at < ?",
                (in_utc(before),),
            ).fetchall()
            for statement in DELETE_PERSON:
                db.executemany(statement, [(row["id"],) for row in old])
            left = db.execute(
                "SELECT COUNT(*) AS therapists FROM people"
                " WHERE made_up_name IS NOT NULL AND role = 'therapist'"
            ).fetchone()
        return left["therapists"]

    def add_spending(self, month: str, dollars: float) -> None:
        with closing(connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO model_spending (month, dollars) VALUES (?, ?) ON CONFLICT (month)"
                " DO UPDATE SET dollars = model_spending.dollars + excluded.dollars",
                (month, dollars),
            )

    def spending(self, month: str) -> float:
        with closing(connect(self.path)) as db:
            row = db.execute(
                "SELECT dollars FROM model_spending WHERE month = ?", (month,)
            ).fetchone()
        return row["dollars"] if row else 0.0

    def ping(self) -> None:
        connect(self.path).close()
