# the class below has a method named list, which hides the builtin inside the class body
# on Python before 3.14; this keeps the annotations from being evaluated there
from __future__ import annotations

import json
from array import array
from contextlib import closing
from datetime import UTC

from depthmap.db import connect
from depthmap.map import ThemeAction
from depthmap.models import (
    DEFAULT_CLIENT_ID,
    Analysis,
    DayCounts,
    Entry,
    Feedback,
    ModelCall,
    RiskResult,
    Usage,
)

SELECT_ENTRY = """
SELECT e.id, e.client_id, e.question_id, e.question_text, e.response, e.created_at,
       e.prompt_version, e.codebook_version, e.provider, e.embedding, e.risk, a.payload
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
    (answer_id, step, model, created_at, seconds, input_tokens, output_tokens, outcome)
VALUES (:answer_id, :step, :model, :created_at, :seconds,
        :input_tokens, :output_tokens, :outcome)
"""

NEWEST_MODEL_CALLS = """
SELECT answer_id, step, model, created_at, seconds, input_tokens, output_tokens, outcome
FROM model_calls ORDER BY id DESC LIMIT ?
"""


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
                " embedding_model, risk) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    entry.id,
                    entry.client_id,
                    entry.question_id,
                    entry.question_text,
                    entry.response,
                    # one fixed format in UTC, so sorting the text sorts by time
                    entry.created_at.astimezone(UTC).isoformat(timespec="microseconds"),
                    entry.prompt_version,
                    entry.codebook_version,
                    entry.provider,
                    # packed as float32, 4 bytes per number
                    None if embedding is None else array("f", embedding).tobytes(),
                    embedding_model,
                    entry.risk.model_dump_json() if entry.risk else None,
                ),
            )
            if entry.analysis is not None:
                db.execute(
                    "INSERT INTO analyses (entry_id, payload) VALUES (?, ?)",
                    (entry.id, entry.analysis.model_dump_json()),
                )
        return entry

    def get(self, entry_id: str) -> Entry | None:
        with closing(connect(self.path)) as db:
            row = db.execute(SELECT_ENTRY + "WHERE e.id = ?", (entry_id,)).fetchone()
        return to_entry(row) if row else None

    def question_history(self, client_id: str) -> list[str]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                "SELECT question_id FROM entries WHERE client_id = ? ORDER BY created_at, rowid",
                (client_id,),
            ).fetchall()
        return [row["question_id"] for row in rows]

    def list(self, client_id: str = DEFAULT_CLIENT_ID, limit: int | None = 20) -> list[Entry]:
        with closing(connect(self.path)) as db:
            rows = db.execute(
                SELECT_ENTRY
                + "WHERE e.client_id = ? ORDER BY e.created_at DESC, e.rowid DESC LIMIT ?",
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
                    action.created_at.astimezone(UTC).isoformat(timespec="microseconds"),
                ),
            )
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
                    feedback.created_at.astimezone(UTC).isoformat(timespec="microseconds"),
                ),
            )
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

    def list_model_calls(self, limit: int) -> list[ModelCall]:
        with closing(connect(self.path)) as db:
            rows = db.execute(NEWEST_MODEL_CALLS, (limit,)).fetchall()
        return [ModelCall(**row) for row in rows]

    def ping(self) -> None:
        connect(self.path).close()
