# Decisions

What was chosen, what was turned down, and the number that decided it. Where no number exists, it says so. The method behind each number is in [EVALS.md](EVALS.md).

| Chosen | Turned down | What decided it |
| --- | --- | --- |
| All of a person's entries in one prompt to answer a question about earlier answers | An agent that searches and reads in up to 4 steps | With Haiku the agent got 35 and 38 of 48 held-out questions right in two runs, the whole prompt 38 both times, with less than half the calls. On the 36 practice questions the agent was ahead, 30 to 26, which is within chance. |
| The same | One search by meaning, which the app did first | It got 28 and 26 of the 48. With the small open model the two were level, 23 each, so the first choice was made on a weaker model. Past 40 entries or 20,000 characters the app still searches. |
| Haiku | Sonnet, for 16 times the price | Themes: 35 of 37 picks right and 35 of 40 found, against 38 of 41 and 38 of 40. Danger: neither missed any of 92 sentences. Questions about earlier answers: 38 of 48 against 46, so Sonnet should answer those once the page has a box for them. |
| Phrase lists first, then a model, to spot danger | Phrase lists alone | Of 60 made-up sentences that say plainly that someone is in danger, the lists caught 40, and 60 with a model behind them. Of 32 that only hint at it, the lists caught 2, with the open model 30 and with Haiku all 32. |
| The same | A small classifier trained for this | It caught 31 of 32 but flagged 16 of the 24 ordinary ones. Given only words such as "been" and "again" it did about as well, so it had learned style. |
| Looking up earlier answers by shared words, with a small local model as an option | The local model for everyone | The model is better: recall@3 0.72 against 0.39. It also takes the server from 143 to 230 MB of its 512, and the keyword program on the live copy does not read earlier answers. This should change when a real model is on. |
| Two themes count as mentioned together from 3 shared answers on | From 2 | In a simulation with unrelated themes and 30 answers, a bar of 2 gave a median of 5 false pairs and a bar of 3 gave 1. |
| The keyword program picks nothing when no word matches | A guess | 12 of its 33 picks were guesses, and none of the 12 was right. |
| A reflection about the one moment that matters most | A summary that stays close to the person's words | With the summary, 19 of 24 replies by Haiku were mostly the answer again. With the one moment it was 5, and 3 in a second run. |
| A reflection that adds nothing | A reflection in the model's own words | No number. In a short trial with the open model it made things up, so it was dropped. |
| A fixed list of 29 themes | Letting the model name them | No number. The Map counts themes over weeks, and "avoidance" one day and "putting things off" the next would not add up. |
| A fixed reply with crisis lines | A reply written by the model | No number. Nobody can check in advance what a model would say to someone in danger. |
| Numbered `.sql` files and a short runner | SQLAlchemy and Alembic | No number. Every query can be read as it is. The cost is that the SQL is written twice, for SQLite and for Postgres. |

## When something breaks

What a person gets who writes that they are in danger. "Direct" is wording the phrase lists know, "indirect" is wording only the model can catch.

| | direct | indirect |
| --- | --- | --- |
| The model is down | crisis lines | an error |
| The model is busy with 20 other answers | crisis lines | an error |
| Too many answers from one address, or the day's model answers used up | crisis lines | an error |
| The database is down | an error with the crisis lines in it | an error |
| No model checks guests (the default), or `DEPTHMAP_CHECK_EVERYONE` has used half of the budget | crisis lines | the usual reply |

The page shows 911 and 988 next to the answer box at all times, and again beside any error. With the database down the full reply is not sent, because it says "Your entry is saved". Whether that case needs a wording of its own is still to be decided (`docs/PENDING.md`).

`test_a_flagged_answer_gets_the_crisis_lines_over_every_limit` in `tests/test_limits.py` and `test_the_crisis_lines_do_not_wait_for_the_model` in `tests/test_api.py` check the rows for limits and a busy model.
