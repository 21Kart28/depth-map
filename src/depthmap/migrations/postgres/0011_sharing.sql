-- a therapist reads what the people they invited share
ALTER TABLE people ADD COLUMN role TEXT NOT NULL DEFAULT 'client';
-- the name of a person made up for the example, who has no username
ALTER TABLE people ADD COLUMN made_up_name TEXT;
-- the name other people see, where that is not the name someone signs in with
ALTER TABLE people ADD COLUMN name TEXT;
-- accepted an invitation once, so the page shows this person a client's screens in any browser, also
-- after the share has ended
ALTER TABLE people ADD COLUMN was_client BOOLEAN NOT NULL DEFAULT false;
-- the themes the client gave an answer. NULL while the analysis's own stand
ALTER TABLE entries ADD COLUMN own_themes TEXT;
-- a code a therapist gives to one client. The row is deleted when the code is used. emergency is
-- what the client should do in an emergency between sessions, in the therapist's words
CREATE TABLE invitations (
    id TEXT PRIMARY KEY,
    therapist_id TEXT NOT NULL,
    code_hash TEXT NOT NULL UNIQUE,
    emergency TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX invitations_therapist ON invitations (therapist_id);
-- one row per client and therapist, made when the client accepts. themes are the ones the client
-- shares. The dates and agreed are the therapist's, agenda is the client's, and both read all of
-- it. consent_version names the text the client said yes to at created_at. unsent_agenda_at is when
-- the risk check held a line back, and only the client reads it. No REFERENCES, as in entries:
-- delete_person() takes the person before their rows
CREATE TABLE shares (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    therapist_id TEXT NOT NULL,
    themes TEXT NOT NULL,
    emergency TEXT NOT NULL,
    consent_version TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    last_session_on DATE,
    next_session_on DATE,
    agreed TEXT,
    agreed_at TIMESTAMPTZ,
    agenda TEXT,
    agenda_at TIMESTAMPTZ,
    unsent_agenda_at TIMESTAMPTZ,
    UNIQUE (client_id, therapist_id)
);
CREATE INDEX shares_therapist ON shares (therapist_id);
-- the answers a client let this therapist see, one by one. CASCADE, so none is left when the
-- answer is deleted or the share is taken back
CREATE TABLE released_answers (
    share_id TEXT NOT NULL REFERENCES shares (id) ON DELETE CASCADE,
    entry_id TEXT NOT NULL REFERENCES entries (id) ON DELETE CASCADE,
    PRIMARY KEY (share_id, entry_id)
);
CREATE INDEX released_answers_entry ON released_answers (entry_id);
-- what is left of a share that one of the two ended, for 30 days: who, and when. The other one is
-- told that. id is the share's
CREATE TABLE ended_shares (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    therapist_id TEXT NOT NULL,
    ended_by TEXT NOT NULL,
    ended_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX ended_shares_client ON ended_shares (client_id);
CREATE INDEX ended_shares_therapist ON ended_shares (therapist_id);
-- each time a therapist opened a client's page, for that client to read. The name and the themes
-- are copies, so a row still says who saw what after the share or the therapist's account is gone
CREATE TABLE share_views (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id TEXT NOT NULL,
    therapist_id TEXT NOT NULL,
    therapist_name TEXT NOT NULL,
    themes TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX share_views_client ON share_views (client_id);
