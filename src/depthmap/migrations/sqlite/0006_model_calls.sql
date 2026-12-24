-- one row per model call. answer_id does not reference entries: a call whose answer was never
-- stored is the one worth looking at
CREATE TABLE model_calls (
    id INTEGER PRIMARY KEY,
    answer_id TEXT NOT NULL,
    step TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL,
    seconds REAL NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    outcome TEXT NOT NULL
);
