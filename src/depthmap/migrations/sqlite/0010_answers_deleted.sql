CREATE INDEX entries_client ON entries (client_id, created_at);
CREATE INDEX theme_actions_client ON theme_actions (client_id);
CREATE INDEX model_calls_client ON model_calls (client_id);
CREATE INDEX sessions_person ON sessions (person_id);
-- when a person last deleted all their answers, so one the model was still reading stays out
ALTER TABLE people ADD COLUMN answers_deleted_at TEXT;
