-- the entry whose question back this one answers. No REFERENCES: a flagged answer is
-- stored even when that entry was deleted while this one was being read
ALTER TABLE entries ADD COLUMN follow_up_to TEXT;
