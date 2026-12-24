-- how many answers went to the model each UTC day, for the daily limit
CREATE TABLE model_use (
    day TEXT PRIMARY KEY,
    answers INTEGER NOT NULL
);
