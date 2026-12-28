-- when a person last deleted all their answers, so one the model was still reading stays out
ALTER TABLE people ADD COLUMN answers_deleted_at TIMESTAMPTZ;
