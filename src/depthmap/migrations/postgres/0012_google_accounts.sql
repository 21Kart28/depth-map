-- which account a Google account opens. google_key is an HMAC of Google's number for the person,
-- made with DEPTHMAP_GOOGLE_ID_KEY: the number itself leads to a public profile on Google Maps.
-- key_check is an HMAC of a fixed text with the same key. When it no longer fits, the key was
-- changed, and every Google account would look new.
-- CASCADE, so DELETE /me takes it along without a change there
CREATE TABLE google_accounts (
    google_key TEXT PRIMARY KEY,
    person_id TEXT NOT NULL UNIQUE REFERENCES people (id) ON DELETE CASCADE,
    key_check TEXT NOT NULL
);
