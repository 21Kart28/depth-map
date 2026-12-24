-- one row per model call. answer_id does not reference entries: a call whose answer was never
-- stored is the one worth looking at
CREATE TABLE model_calls (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    answer_id TEXT NOT NULL,
    step TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    seconds DOUBLE PRECISION NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    outcome TEXT NOT NULL
);
