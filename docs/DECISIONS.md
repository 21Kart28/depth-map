# Decisions

What was chosen, what was turned down, and the number that decided it. Where no number exists, it says so. The method behind each number is in [EVALS.md](EVALS.md).

| Chosen | Turned down | What decided it |
| --- | --- | --- |
| All of a person's entries in one prompt to answer a question about earlier answers | An agent that searches and reads in up to 4 steps | With Haiku the agent got 35 and 38 of 48 held-out questions right in two runs, the whole prompt 38 both times, with less than half the calls. On the 36 practice questions the agent was ahead, 30 to 26, which is within chance. |
| The same | One search by meaning, which the app did first | It got 28 and 26 of the 48, and 27 of the 36 practice questions, where the whole prompt got 26. So the lead rests on the held-out questions alone. With the small open model the two were level, 23 each, so the first choice was made on a weaker model. Past 40 entries or 20,000 characters the app still searches. |
| Haiku | Sonnet, for 16 times the price | Themes: 35 of 37 picks right and 35 of 40 found, against 38 of 41 and 38 of 40. Danger: neither missed any of 92 sentences. Questions about earlier answers: 38 of 48 against 46, so Sonnet should answer those once the page has a box for them. |
| Haiku for every visitor of the live page, up to $5 a month | An invite code, with keywords for everyone else | A visitor without a code saw no model at all, and the keyword program had 1 of 5 picks right. An answer costs about $0.001, so $5 is about 5,000 of them. |
| Phrase lists first, then a model, to spot danger | Phrase lists alone | Of 60 made-up sentences that say plainly that someone is in danger, the lists caught 40, and 60 with a model behind them. Of 32 that only hint at it, the lists caught 2, with the open model 30 and with Haiku all 32. |
| The same | A small classifier trained for this | It caught 31 of 32 but flagged 16 of the 24 ordinary ones. Given only words such as "been" and "again" it did about as well, so it had learned style. |
| No earlier answers in the prompt for a new one, unless the small local model is on to find them | The 3 that share the most words, which the app did until December 2026 | Of what shared words showed, 13% was relevant, and they showed something in all 35 lookups where nothing was. Every score of themes and replies was made without earlier answers, so now the app does what was scored. The local model finds more (recall@3 0.72 against 0.39) and takes the server from 143 to 230 MB of its 512. The answer that a follow-up question is about always goes in. |
| Two themes count as mentioned together from 3 shared answers on | From 2 | In a simulation with unrelated themes and 30 answers, a bar of 2 gave a median of 5 false pairs and a bar of 3 gave 1. |
| The keyword program picks few themes | A guess when no word matches, and matches on words such as "from", "after" and "back" | Of 12 guesses none was right. On 248 made-up diary answers four such words made 101 picks, so the Map said things about people that were not true. Without both it picks 5 themes for the 25 test answers, 1 of them right. |
| A reflection about the one moment that matters most | A summary that stays close to the person's words | With the summary, 19 of 24 replies by Haiku were mostly the answer again. With the one moment it was 5, and 3 in a second run. |
| A reflection that adds nothing | A reflection in the model's own words | No number. In a short trial with the open model it made things up, so it was dropped. |
| A fixed list of 29 themes | Letting the model name them | No number. The Map counts themes over weeks, and "avoidance" one day and "putting things off" the next would not add up. |
| A fixed reply with crisis lines | A reply written by the model | No number. Nobody can check in advance what a model would say to someone in danger. |
| A theme "keeps coming back" from 3 answers over 14 days on | From 2, or from any number in a week | No number. It is a guess that has to be checked with people who use it for weeks. An answer and its follow-ups count as one. |
| The build of the page waits until the API runs the same commit | Two hosts that deploy on their own | A new page on the old API stored answers under the wrong person (tried on a copy). If the API never comes up, the build fails and the old page stays. |
| Eval results as a file attached to the run | A branch for each run | Vercel tried to build those branches, which hold no page, and failed. |
| Numbered `.sql` files and a short runner | SQLAlchemy and Alembic | No number. Every query can be read as it is. The cost is that the SQL is written twice, for SQLite and for Postgres. |

## When something breaks

What a person gets who writes that they are in danger. "Direct" is wording the phrase lists know, "indirect" is wording only the model can catch.

| | direct | indirect |
| --- | --- | --- |
| The model is down | crisis lines | an error |
| The model is busy with 20 other answers | crisis lines | an error |
| Too many answers from one address | an error with the crisis lines in it, and nothing is stored | an error |
| The day's model answers or the month's budget are used up | crisis lines | an error |
| The database is down | an error with the crisis lines in it | an error |
| No model reads the answer: there is no key, or an invite code is set and the person has not given it | crisis lines | the usual reply |

The page shows 911 and 988 next to the answer box at all times, and again beside any error. With the database down the full reply is not sent, because it says "Your entry is saved". Whether that case needs a wording of its own is still to be decided (`docs/PENDING.md`).

`test_a_flagged_answer_over_the_rate_limit_is_refused_with_the_crisis_lines` in `tests/test_limits.py` and `test_the_crisis_lines_do_not_wait_for_the_model` in `tests/test_api.py` check the rows for limits and a busy model.
