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

SELECT_ENTRY = """
SELECT e.id, e.client_id, e.question_id, e.question_text, e.response, e.created_at,
       e.prompt_version, e.codebook_version, e.provider, e.follow_up_to, e.embedding,
       e.risk, a.payload
FROM entries e LEFT JOIN analyses a ON a.entry_id = e.id
"""

USAGE_BY_DAY = """
SELECT substr(created_at, 1, 10) AS day,
       COUNT(DISTINCT answered_by) AS sessions,
       COUNT(answered_by) AS answers,
       COUNT(*) - COUNT(answered_by) AS feedback
FROM (
    SELECT created_at, client_id, client_id AS answered_by FROM entries
    UNION ALL
    SELECT created_at, client_id, NULL FROM feedback
) AS sent
WHERE client_id NOT LIKE 'smoke-%'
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

NEWEST_MODEL_CALLS = """
SELECT answer_id, client_id, step, model, created_at, seconds, input_tokens, output_tokens,
       outcome
FROM model_calls ORDER BY id DESC LIMIT ?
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


def to_entry(row) -> Entry:
    fields = dict(row)
    del fields["embedding"]
    # a flagged entry has no analyses row, and an entry from before the risk check has no risk
    payload, risk = fields.pop("payload"), fields.pop("risk")
    return Entry(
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
            db.execute(
                "INSERT INTO entries (id, client_id, question_id, question_text, response,"
                " created_at, prompt_version, codebook_version, provider, embedding,"
                " embedding_model, risk, follow_up_to)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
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
                ),
            )
            if entry.analysis is not None:
                db.execute(
                    "INSERT INTO analyses (entry_id, payload) VALUES (?, ?)",
                    (entry.id, entry.analysis.model_dump_json()),
                )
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
            db.execute(
                "INSERT INTO theme_actions (client_id, theme_id, action, payload, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    action.client_id,
                    action.theme_id,
                    action.action,
                    json.dumps(action.payload),
                    in_utc(action.created_at),
                ),
            )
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
                " FROM entries WHERE client_id NOT LIKE 'smoke-%'"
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
                db.execute(
                    "INSERT INTO people (id, username, password_hash, invited, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        person.id,
                        person.username,
                        person.password_hash,
                        person.invited,
                        in_utc(person.created_at),
                    ),
                )
        except sqlite3.IntegrityError:
            # from None: postgres writes the name into its message
            raise NameTaken from None

    def upgrade_guest(self, person: Person) -> bool:
        try:
            with closing(connect(self.path)) as db, db:
                changed = db.execute(
                    "UPDATE people SET username = ?, password_hash = ?, invited = invited OR ?"
                    " WHERE id = ? AND username IS NULL",
                    (person.username, person.password_hash, person.invited, person.id),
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
                db.execute(
                    "INSERT INTO sessions (token_hash, person_id, expires_at) VALUES (?, ?, ?)",
                    (
                        session.token_hash,
                        session.person_id,
                        in_utc(session.expires_at) if session.expires_at else None,
                    ),
                )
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
        with closing(connect(self.path)) as db, db:
            # first, so an answer being stored either is there to delete or finds this date
            db.execute(
                "UPDATE people SET answers_deleted_at = ? WHERE id = ?",
                (in_utc(datetime.now(UTC)), client_id),
            )
            for statement in DELETE_ANSWERS:
                db.execute(statement, (client_id,))

    def delete_person(self, client_id: str) -> None:
        with closing(connect(self.path)) as db, db:
            # the person goes before their answers, which check_person() relies on
            db.execute("DELETE FROM sessions WHERE person_id = ?", (client_id,))
            db.execute("DELETE FROM people WHERE id = ?", (client_id,))
            for statement in DELETE_ANSWERS:
                db.execute(statement, (client_id,))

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
