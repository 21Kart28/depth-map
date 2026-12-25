-- what the model calls of each UTC month cost. A sum of its own, because the calls of a person
-- who deletes their answers go away and the money stays spent
CREATE TABLE model_spending (
    month TEXT PRIMARY KEY,
    dollars DOUBLE PRECISION NOT NULL
);
