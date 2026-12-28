# the class below has a method named list, which hides the builtin inside the class body
# on Python before 3.14; this keeps the annotations from being evaluated there
from __future__ import annotations

import json
from datetime import UTC, datetime

import psycopg
from psycopg.rows import dict_row

from depthmap.db import AnswersDeleted, NameTaken, PersonGone, QuestionGone
from depthmap.map import ThemeAction
from depthmap.migrate import migrate_postgres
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
SELECT to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD') AS day,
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
INSERT INTO model_use (day, answers) VALUES (%s, 1)
ON CONFLICT (day) DO UPDATE SET answers = model_use.answers + 1 WHERE model_use.answers < %s
RETURNING answers
"""


ADD_MODEL_CALL = """
INSERT INTO model_calls
    (answer_id, client_id, step, model, created_at, seconds, input_tokens, output_tokens,
     outcome)
VALUES (%(answer_id)s, %(client_id)s, %(step)s, %(model)s, %(created_at)s, %(seconds)s,
        %(input_tokens)s, %(output_tokens)s, %(outcome)s)
"""

NEWEST_MODEL_CALLS = """
SELECT answer_id, client_id, step, model, created_at, seconds, input_tokens, output_tokens,
       outcome
FROM model_calls ORDER BY id DESC LIMIT %s
"""


def check_person(db, client_id: str, written_at: datetime | None = None) -> None:
    # the lock makes someone deleting this person wait for the commit, and their delete then finds
    # the new row too. If the delete came first, raising undoes the insert
    if client_id in (DEFAULT_CLIENT_ID, NOBODY):
        return
    found = db.execute(
        "SELECT answers_deleted_at FROM people WHERE id = %s FOR SHARE", (client_id,)
    ).fetchone()
    if not found:
        raise PersonGone
    deleted_at = found["answers_deleted_at"]
    if written_at and deleted_at and written_at <= deleted_at:
        raise AnswersDeleted


# the answers of one person and everything made from them. analyses points at entries, so it is
# emptied first; the vectors are a column of entries
DELETE_ANSWERS = (
    "DELETE FROM analyses WHERE entry_id IN (SELECT id FROM entries WHERE client_id = %s)",
    "DELETE FROM entries WHERE client_id = %s",
    "DELETE FROM theme_actions WHERE client_id = %s",
    "DELETE FROM feedback WHERE client_id = %s",
    "DELETE FROM model_calls WHERE client_id = %s",
)

# one entry and its follow-ups, whose questions were made from it
THREAD = """(
    WITH RECURSIVE thread (id) AS (
        SELECT id FROM entries WHERE id = %(id)s AND client_id = %(client_id)s
        UNION
        SELECT e.id FROM entries e JOIN thread ON e.follow_up_to = thread.id
        WHERE e.client_id = %(client_id)s
    )
    SELECT id FROM thread
)"""
DELETE_ENTRY = (
    f"DELETE FROM analyses WHERE entry_id IN {THREAD}",
    f"DELETE FROM model_calls WHERE client_id = %(client_id)s AND answer_id IN {THREAD}",
    f"DELETE FROM entries WHERE id IN {THREAD}",
)


def to_entry(row) -> Entry:
    fields = dict(row)
    del fields["embedding"]
    # JSONB comes back already parsed, so model_validate and not model_validate_json
    payload, risk = fields.pop("payload"), fields.pop("risk")
    # postgres gives times in the session's time zone; the API shows UTC either way
    fields["created_at"] = fields["created_at"].astimezone(UTC)
    return Entry(
        analysis=Analysis.model_validate(payload) if payload else None,
        risk=RiskResult.model_validate(risk) if risk else None,
        **fields,
    )


def to_person(row) -> Person | None:
    return Person(**row | {"created_at": row["created_at"].astimezone(UTC)}) if row else None


class PostgresRepository:
    def __init__(self, url: str):
        self.url = url
        self._migrated = False

    def connect(self) -> psycopg.Connection:
        # a connection per call, as in SQLiteRepository; the tables are brought up to date on
        # the first one, which the app opens when it starts
        db = psycopg.connect(self.url, row_factory=dict_row, connect_timeout=10)
        if not self._migrated:
            migrate_postgres(db)
            self._migrated = True
        return db

    def add(
        self,
        entry: Entry,
        embedding: list[float] | None = None,
        embedding_model: str | None = None,
    ) -> Entry:
        # leaving the with block commits and closes the connection
        with self.connect() as db:
            db.execute(
                "INSERT INTO entries (id, client_id, question_id, question_text, response,"
                " created_at, prompt_version, codebook_version, provider, embedding,"
                " embedding_model, risk, follow_up_to)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    entry.id,
                    entry.client_id,
                    entry.question_id,
                    entry.question_text,
                    entry.response,
                    entry.created_at,
                    entry.prompt_version,
                    entry.codebook_version,
                    entry.provider,
                    embedding,
                    embedding_model,
                    entry.risk.model_dump_json() if entry.risk else None,
                    entry.follow_up_to,
                ),
            )
            if entry.analysis is not None:
                db.execute(
                    "INSERT INTO analyses (entry_id, payload) VALUES (%s, %s)",
                    (entry.id, entry.analysis.model_dump_json()),
                )
            # the fixed reply says a flagged entry is saved, so a delete meanwhile does not stop it
            check_person(db, entry.client_id, entry.created_at if entry.analysis else None)
            # after check_person(), which waits for a delete that is running
            if entry.analysis and entry.follow_up_to:
                asked = "SELECT 1 FROM entries WHERE id = %s"
                if not db.execute(asked, (entry.follow_up_to,)).fetchone():
                    raise QuestionGone
        return entry

    def get(self, entry_id: str) -> Entry | None:
        with self.connect() as db:
            row = db.execute(SELECT_ENTRY + "WHERE e.id = %s", (entry_id,)).fetchone()
        return to_entry(row) if row else None

    def question_history(self, client_id: str) -> list[str]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT question_id FROM entries WHERE client_id = %s"
                " AND follow_up_to IS NULL ORDER BY created_at, seq",
                (client_id,),
            ).fetchall()
        return [row["question_id"] for row in rows]

    def list(
        self,
        client_id: str = DEFAULT_CLIENT_ID,
        limit: int | None = 20,
        analyzed: bool = False,
    ) -> list[Entry]:
        where = "WHERE e.client_id = %s " + ("AND a.payload IS NOT NULL " if analyzed else "")
        with self.connect() as db:
            rows = db.execute(
                SELECT_ENTRY + where + "ORDER BY e.created_at DESC, e.seq DESC LIMIT %s",
                # LIMIT NULL means no limit in postgres
                (client_id, limit),
            ).fetchall()
        return [to_entry(row) for row in rows]

    def list_with_embeddings(
        self, client_id: str, embedding_model: str
    ) -> list[tuple[Entry, list[float]]]:
        with self.connect() as db:
            rows = db.execute(
                SELECT_ENTRY
                + "WHERE e.client_id = %s AND e.embedding_model = %s"
                + " ORDER BY e.created_at DESC, e.seq DESC",
                (client_id, embedding_model),
            ).fetchall()
        return [(to_entry(row), row["embedding"]) for row in rows]

    def add_action(self, action: ThemeAction) -> ThemeAction:
        with self.connect() as db:
            db.execute(
                "INSERT INTO theme_actions (client_id, theme_id, action, payload, created_at)"
                " VALUES (%s, %s, %s, %s, %s)",
                (
                    action.client_id,
                    action.theme_id,
                    action.action,
                    json.dumps(action.payload),
                    action.created_at,
                ),
            )
            check_person(db, action.client_id)
        return action

    def list_actions(self, client_id: str) -> list[ThemeAction]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT client_id, theme_id, action, payload, created_at FROM theme_actions"
                " WHERE client_id = %s ORDER BY id",
                (client_id,),
            ).fetchall()
        return [
            ThemeAction(**row | {"created_at": row["created_at"].astimezone(UTC)}) for row in rows
        ]

    def add_feedback(self, feedback: Feedback) -> Feedback:
        with self.connect() as db:
            db.execute(
                "INSERT INTO feedback (client_id, text, created_at) VALUES (%s, %s, %s)",
                (feedback.client_id, feedback.text, feedback.created_at),
            )
            check_person(db, feedback.client_id)
        return feedback

    def usage(self) -> Usage:
        with self.connect() as db:
            row = db.execute(
                "SELECT COUNT(DISTINCT client_id) AS sessions, COUNT(*) AS answers"
                " FROM entries WHERE client_id NOT LIKE 'smoke-%'"
            ).fetchone()
        return Usage(**row)

    def usage_by_day(self) -> list[DayCounts]:
        with self.connect() as db:
            rows = db.execute(USAGE_BY_DAY).fetchall()
        return [DayCounts(**row) for row in rows]

    def claim_model_answer(self, day: str, limit: int) -> bool:
        with self.connect() as db:
            return db.execute(CLAIM_MODEL_ANSWER, (day, limit)).fetchone() is not None

    def add_model_calls(self, calls: list[ModelCall]) -> None:
        with self.connect() as db, db.cursor() as cursor:
            cursor.executemany(ADD_MODEL_CALL, [call.model_dump() for call in calls])
            for client_id in {call.client_id for call in calls}:
                check_person(db, client_id)

    def list_model_calls(self, limit: int) -> list[ModelCall]:
        with self.connect() as db:
            rows = db.execute(NEWEST_MODEL_CALLS, (limit,)).fetchall()
        return [
            ModelCall(**row | {"created_at": row["created_at"].astimezone(UTC)}) for row in rows
        ]

    def list_feedback(self, client_id: str) -> list[Feedback]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT client_id, text, created_at FROM feedback WHERE client_id = %s ORDER BY id",
                (client_id,),
            ).fetchall()
        return [Feedback(**row | {"created_at": row["created_at"].astimezone(UTC)}) for row in rows]

    def count_entries(self, client_id: str) -> int:
        with self.connect() as db:
            row = db.execute(
                "SELECT COUNT(*) AS answers FROM entries WHERE client_id = %s", (client_id,)
            ).fetchone()
        return row["answers"]

    def add_person(self, person: Person) -> None:
        try:
            with self.connect() as db:
                db.execute(
                    "INSERT INTO people (id, username, password_hash, invited, created_at)"
                    " VALUES (%s, %s, %s, %s, %s)",
                    (
                        person.id,
                        person.username,
                        person.password_hash,
                        person.invited,
                        person.created_at,
                    ),
                )
        except psycopg.errors.UniqueViolation:
            # from None: postgres writes the name into its message
            raise NameTaken from None

    def upgrade_guest(self, person: Person) -> bool:
        try:
            with self.connect() as db:
                changed = db.execute(
                    "UPDATE people SET username = %s, password_hash = %s, invited = invited OR %s"
                    " WHERE id = %s AND username IS NULL",
                    (person.username, person.password_hash, person.invited, person.id),
                ).rowcount
                if changed:
                    # a guest's token never expires, an account's has to
                    db.execute("DELETE FROM sessions WHERE person_id = %s", (person.id,))
        except psycopg.errors.UniqueViolation:
            raise NameTaken from None
        return bool(changed)

    def invite(self, client_id: str) -> None:
        with self.connect() as db:
            db.execute("UPDATE people SET invited = true WHERE id = %s", (client_id,))

    def find_account(self, username: str) -> Person | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM people WHERE username = %s", (username,)).fetchone()
        return to_person(row)

    def find_person(self, token_hash: str, now: datetime) -> Person | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT people.* FROM sessions JOIN people ON people.id = person_id"
                " WHERE token_hash = %s AND (expires_at IS NULL OR expires_at > %s)",
                (token_hash, now),
            ).fetchone()
        return to_person(row)

    def add_session(self, session: Session) -> None:
        try:
            with self.connect() as db:
                db.execute(
                    "DELETE FROM sessions WHERE person_id = %s AND expires_at < %s",
                    (session.person_id, datetime.now(UTC)),
                )
                db.execute(
                    "INSERT INTO sessions (token_hash, person_id, expires_at) VALUES (%s, %s, %s)",
                    (
                        session.token_hash,
                        session.person_id,
                        session.expires_at,
                    ),
                )
        except psycopg.errors.ForeignKeyViolation:
            raise PersonGone from None

    def delete_session(self, token_hash: str) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))

    def delete_entry(self, client_id: str, entry_id: str) -> None:
        with self.connect() as db:
            # waits for an answer being stored, which can be a follow-up to this one
            db.execute("SELECT 1 FROM people WHERE id = %s FOR UPDATE", (client_id,))
            for statement in DELETE_ENTRY:
                db.execute(statement, {"id": entry_id, "client_id": client_id})

    def delete_answers(self, client_id: str) -> None:
        with self.connect() as db:
            # first, so an answer being stored either is there to delete or finds this date
            db.execute(
                "UPDATE people SET answers_deleted_at = %s WHERE id = %s",
                (datetime.now(UTC), client_id),
            )
            for statement in DELETE_ANSWERS:
                db.execute(statement, (client_id,))

    def delete_person(self, client_id: str) -> None:
        with self.connect() as db:
            # the person goes before their answers, which check_person() relies on
            db.execute("DELETE FROM sessions WHERE person_id = %s", (client_id,))
            db.execute("DELETE FROM people WHERE id = %s", (client_id,))
            for statement in DELETE_ANSWERS:
                db.execute(statement, (client_id,))

    def add_spending(self, month: str, dollars: float) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO model_spending (month, dollars) VALUES (%s, %s) ON CONFLICT (month)"
                " DO UPDATE SET dollars = model_spending.dollars + excluded.dollars",
                (month, dollars),
            )

    def spending(self, month: str) -> float:
        with self.connect() as db:
            row = db.execute(
                "SELECT dollars FROM model_spending WHERE month = %s", (month,)
            ).fetchone()
        return row["dollars"] if row else 0.0

    def ping(self) -> None:
        self.connect().close()
