-- the tables as they were before migrations; IF NOT EXISTS lets a file made back then be
-- taken over as it is
CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    category TEXT
);
CREATE TABLE IF NOT EXISTS entries (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    question_text TEXT NOT NULL,
    response TEXT NOT NULL,
    created_at TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    codebook_version TEXT NOT NULL,
    provider TEXT NOT NULL,
    embedding BLOB
);
CREATE TABLE IF NOT EXISTS analyses (
    entry_id TEXT PRIMARY KEY REFERENCES entries (id),
    payload TEXT NOT NULL
);
