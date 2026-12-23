ALTER TABLE entries ADD COLUMN risk TEXT;
CREATE TABLE theme_actions (
    id INTEGER PRIMARY KEY,
    client_id TEXT NOT NULL,
    theme_id TEXT NOT NULL,
    action TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
