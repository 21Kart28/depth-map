-- the name of the provider that made the vector, so vectors from two models are never compared
ALTER TABLE entries ADD COLUMN embedding_model TEXT;
-- only the offline word count makes 64 numbers, and here they take 4 bytes each; a longer
-- vector from before this file keeps no name and is not used again
UPDATE entries SET embedding_model = 'fake:hash-64' WHERE length(embedding) = 256;
