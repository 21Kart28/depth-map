-- one row per guest or account; a guest has no username. The id is the client_id in the other
-- tables. Entries from before this file have the id a browser made up, so no row here owns them
CREATE TABLE people (
    id TEXT PRIMARY KEY,
    username TEXT UNIQUE,
    password_hash TEXT,
    invited BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
-- only the sha256 of a token is kept, so nobody can sign in with a copy of this table
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY,
    person_id TEXT NOT NULL REFERENCES people (id),
    expires_at TIMESTAMPTZ
);
-- an answer that failed leaves calls but no entry, so without this nothing says whose they are
ALTER TABLE model_calls ADD COLUMN client_id TEXT;
