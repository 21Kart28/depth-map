-- the same tables as the SQLite files, with Postgres types for time, the vector and JSON
CREATE TABLE questions (
    id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    category TEXT
);
CREATE TABLE entries (
    -- insert order, for two entries with the same created_at; SQLite has rowid for this
    seq BIGINT GENERATED ALWAYS AS IDENTITY,
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    response TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    prompt_version TEXT NOT NULL,
    codebook_version TEXT NOT NULL,
    provider TEXT NOT NULL,
    embedding REAL[],
    risk JSONB
);
CREATE TABLE analyses (
    entry_id TEXT PRIMARY KEY REFERENCES entries (id),
    payload JSONB NOT NULL
);
CREATE TABLE theme_actions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id TEXT NOT NULL,
    theme_id TEXT NOT NULL,
    action TEXT NOT NULL,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
