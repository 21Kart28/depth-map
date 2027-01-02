-- a therapist reads the Maps people share with them
ALTER TABLE people ADD COLUMN role TEXT NOT NULL DEFAULT 'patient';
-- the name of a person made up for the example, who has no username
ALTER TABLE people ADD COLUMN made_up_name TEXT;
-- one row per invite: the themes a person lets one therapist read. therapist_id is empty until
-- the code is used, and from then on code_hash is. No REFERENCES, as in entries: delete_person()
-- takes the person before their rows
CREATE TABLE shares (
    id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL,
    therapist_id TEXT,
    code_hash TEXT UNIQUE,
    themes TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    accepted_at TIMESTAMPTZ,
    changed_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX shares_patient ON shares (patient_id);
CREATE INDEX shares_therapist ON shares (therapist_id);
-- each time a therapist opened a person's Map, for that person to read. The name and the themes
-- are copies, so a row still says who saw what after the share or the therapist's account is gone
CREATE TABLE share_views (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    patient_id TEXT NOT NULL,
    therapist_id TEXT NOT NULL,
    therapist_name TEXT NOT NULL,
    themes TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX share_views_patient ON share_views (patient_id);
