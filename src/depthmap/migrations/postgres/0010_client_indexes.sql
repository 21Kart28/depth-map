-- in the order delete_person() goes through the tables. The version before this one may be running
-- it at the same time, and in another order the two could block each other
CREATE INDEX sessions_person ON sessions (person_id);
CREATE INDEX entries_client ON entries (client_id, created_at);
CREATE INDEX theme_actions_client ON theme_actions (client_id);
CREATE INDEX model_calls_client ON model_calls (client_id);
