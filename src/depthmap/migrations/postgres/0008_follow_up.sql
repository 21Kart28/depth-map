-- the entry whose question back this one answers. No REFERENCES: when that entry is deleted while
-- this one is being read, this one is stored all the same, as any other answer is
ALTER TABLE entries ADD COLUMN follow_up_to TEXT;
