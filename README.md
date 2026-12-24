# Depth Map

Depth Map asks one specific question at a time, finds the themes in each answer, and shows which themes keep coming back over the weeks, with a link to every answer behind them.

**Try it: https://depth-map-gray.vercel.app** (type made-up answers only). The free server sleeps when nobody is using it, so the first question can take about half a minute.

The live copy runs on a keyword program instead of an AI model, because it has no login and anyone could spend the API key. Its themes are rough and its reflections are placeholders. With a key, the same code uses an Anthropic model.

| The Map | A question |
| --- | --- |
| ![The Map: three themes, each with its answers as dots on a shared timeline](docs/images/map.jpg) | ![A question with an answer typed in](docs/images/question.jpg) |

The Map needs answers at least 14 days apart, so a first visit shows an example. Its answers and their themes were written by hand (`scripts/example_map.py`); the counts and dates come from the same `compute()` the API uses.

Results so far. The real model has not been scored.

| what | scored on | result |
| --- | --- | --- |
| Finding related earlier answers, by meaning (a small model that runs offline) | 61 lookups, 4 held-out made-up people | recall@3 0.72 |
| The same, by shared words (the default) | the same | recall@3 0.39; 3 picked at random average 0.15 |
| Risk check, phrase lists | 153 held-out Reddit users, real posts | caught 81 of 91 at risk, and flagged 41 of the 62 others |
| Risk check, phrase lists | 56 made-up sentences, indirect wording | caught 2 of 32, and flagged 2 of the 24 others |
| Picking themes, keyword program | 25 made-up answers | precision 0.16, recall 0.13 |

The risk check is the weak part: on the Reddit users it does no better than flagging everyone.

## How it works

```mermaid
flowchart TD
    web["Web page<br>React, on Vercel"] -->|"POST /entries"| api["API<br>FastAPI, on Render"]
    api --> screen{"Risk check"}
    screen -->|flagged| fixed["Fixed reply<br>with crisis lines"]
    screen -->|clear| earlier["Up to 3 related<br>earlier answers"]
    earlier --> model["Model or<br>keyword program"]
    model --> rules["Wording rules:<br>no advice, no diagnosis"]
    rules --> db[("Postgres<br>on Neon")]
    fixed --> db
    db -->|"GET /map"| map["Themes in 3 or more answers<br>over 14 or more days"]
```

- The risk check runs before anything else. A flagged answer never reaches the model that writes reflections, and its reply is fixed text.
- The model picks themes only from a fixed list of 22 (`src/depthmap/data/codebook.json`), so the same theme has the same name every time and can be counted.
- A reply that breaks the wording rules is asked for once more. A second failure is an error, and nothing is stored.
- The Map only counts. Every theme on it lists the answers it came from.
- Storage sits behind one interface with three versions: in memory, SQLite and Postgres. The same tests run on all three.

## How the evals work

### Themes

`eval/themes.json` holds 25 made-up answers, each labeled with the themes it should get, 38 labels in all. `eval/run_themes.py` sends every answer through `POST /entries` and compares. Precision is the share of picked themes that were right, and recall is the share of labeled themes that were found.

Run on 2026-12-22 against the live API at commit `9c06170`, with the keyword program and the labels in this repo: **precision 0.16 (5 of 32), recall 0.13 (5 of 38)**. The keyword program is a stand-in that matches words in a theme's name, so this is a baseline to compare a model with. The set has not been run on the real model.

<details>
<summary>Every theme</summary>

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 5 | 1 | 0.20 | 0.33 |
| seeking-reassurance | 2 | 0 | 0 | n/a | 0.00 |
| withdrawing-after-conflict | 1 | 1 | 0 | 0.00 | 0.00 |
| anticipating-rejection | 3 | 0 | 0 | n/a | 0.00 |
| caretaking-at-cost | 1 | 1 | 0 | 0.00 | 0.00 |
| wanting-acknowledgment | 1 | 0 | 0 | n/a | 0.00 |
| putting-off-task | 1 | 0 | 0 | n/a | 0.00 |
| distracting-from-feeling | 1 | 1 | 0 | 0.00 | 0.00 |
| avoiding-person | 1 | 1 | 0 | 0.00 | 0.00 |
| avoiding-decision | 1 | 0 | 0 | n/a | 0.00 |
| replaying-conversation | 1 | 1 | 0 | 0.00 | 0.00 |
| rehearsing-failure | 1 | 0 | 0 | n/a | 0.00 |
| self-criticism-after-mistake | 1 | 2 | 0 | 0.00 | 0.00 |
| friendships | 2 | 0 | 0 | n/a | 0.00 |
| work-or-school | 4 | 4 | 1 | 0.25 | 0.25 |
| routine-and-sleep | 1 | 1 | 0 | 0.00 | 0.00 |
| activity-dropped-or-resumed | 2 | 1 | 0 | 0.00 | 0.00 |
| wanting-change | 2 | 2 | 0 | 0.00 | 0.00 |
| reasons-to-stay | 1 | 0 | 0 | n/a | 0.00 |
| went-well | 4 | 7 | 2 | 0.29 | 0.50 |
| own-contribution | 3 | 2 | 0 | 0.00 | 0.00 |
| naming-a-need | 1 | 3 | 1 | 0.33 | 1.00 |
| all codes (micro) | 38 | 32 | 5 | 0.16 | 0.13 |

`n/a` means the theme was never picked.

</details>

### Earlier answers

Before each analysis the app looks up to 3 of the same person's earlier answers to show the model. `eval/run_retrieval.py` checks that lookup on the answers of 7 made-up people. Every choice was made on 3 of them: the methods, their settings, and the score an answer needs to be shown. The other 4 were scored once, after that.

| the 3 shown, held-out people | recall@3 | MRR@3 |
| --- | --- | --- |
| by meaning, all-MiniLM-L6-v2 on this machine (optional) | 0.72 (0.63 to 0.81) | 0.78 (0.67 to 0.88) |
| by shared words, rare ones count more (the default) | 0.39 (0.28 to 0.50) | 0.35 (0.24 to 0.46) |
| by shared words, all counting the same | 0.26 (0.15 to 0.37) | 0.24 (0.14 to 0.36) |
| by shared words, hashed into 64 counts (used until December 2026) | 0.18 (0.09 to 0.28) | 0.17 (0.08 to 0.28) |
| 3 at random, on average | 0.15 | |

Recall@3 is the share of the relevant answers that made it into the 3 shown. MRR@3 is 1 when the first answer shown is relevant, 1/2 when it is the second, 1/3 when it is the third, and 0 when none is. The brackets are 95% intervals. They come from drawing whole situations again and again, because two answers about the same situation tend to be found or missed together.

- Meaning beats shared words by 0.33 (0.21 to 0.46). For "The radiator is warm again", the model finds "The heater in my flat stopped working on Monday", and shared words do not.
- Neither knows when to stay quiet. In 35 lookups nothing earlier was relevant, and shared words showed something in all 35, meaning in 30.
- All 7 people come from one project and tell similar stories, such as a broken heater or a dentist visit. The intervals say how the numbers move with other situations like these, not with other people. Every scored lookup had at least 10 earlier answers to choose from, so a new user is not measured.

### Risk check

The phrase lists run first on every answer. Two scripts compare them with a small trained model (TF-IDF and logistic regression) that is not in the app. `eval/run_risk_baseline.py` trains it on 86 made-up sentences and scores 56 others. `eval/cssrs.py` does the same on real posts, the public [Reddit C-SSRS dataset](https://zenodo.org/records/2667859): 347 users to train on and 153 others to score.

| | made-up, risky caught | made-up, false alarms | Reddit, at risk caught | Reddit, false alarms |
| --- | --- | --- | --- | --- |
| published Suicide Risk Lexicon | 0 of 32 | 2 of 24 | 79 of 91 | 38 of 62 |
| the app's phrase lists | 2 of 32 | 2 of 24 | 81 of 91 | 41 of 62 |
| trained model | 31 of 32 | 16 of 24 | 88 of 91 | 51 of 62 |
| the same model, given only small words | 29 of 32 | 13 of 24 | 86 of 91 | 42 of 62 |

- The trained model catches more by flagging more. F2 is one score for both kinds of mistake, and it counts a miss as worse than a false alarm. On Reddit the model gets 0.87 (0.84 to 0.90), and flagging everyone gets 0.88.
- It learned writing style more than risk. Given only words like "been", "again" and "me", it does about as well.
- The phrase lists look better on Reddit because each user is judged on about 31 posts at once, and one matching phrase in any of them is enough. The app judges one answer at a time.
- The made-up sentences were written as wording the lists had not been tuned for, which counts against the lists.

## Known limits

- The real model has not been scored, so there is no accuracy number for it.
- The eval answers are synthetic. Their labels were written for this project and no clinician has checked them. Most themes have one or two labels, too few to say anything about a single theme.
- The risk check's phrase lists miss most indirect wording (2 of 32). They catch 44 of 44 direct sentences, but the project's own lists were written around those, so that says nothing about new wording. The second check, a model call, is off on the live copy and has not been measured.
- There is no login. Anyone who has a browser's random ID can read that browser's answers, and there is no way to delete them from the page.
- Not a medical device. It does not diagnose, treat, or replace care from a licensed professional.

`docs/PENDING.md` lists everything that would have to change before real use.

## Run it

Needs Python 3.11+. Without an API key it runs offline on the keyword program.

```bash
python -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m depthmap                    # in the terminal
uvicorn depthmap.api:app              # or the API, on port 8000
pytest
```

`docs/RUNNING.md` covers the API, the web app, Postgres, Docker and every setting. `DEPLOY.md` has the hosting steps.
