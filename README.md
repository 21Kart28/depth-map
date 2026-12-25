# Depth Map

Depth Map asks one specific question at a time, finds the themes in each answer, and shows which themes keep coming back over the weeks, with a link to every answer behind them.

**Try it: https://depth-map-gray.vercel.app** (type made-up answers only). The free server sleeps when nobody is using it, so the first question can take about half a minute.

The live copy runs on a keyword program instead of an AI model, because it has no login and anyone could spend the API key. Its themes are rough and its reflections are placeholders. With a key, the same code uses an Anthropic model.

| The Map | A question |
| --- | --- |
| ![The Map of a made-up person, with one theme picked and its answers beside it](docs/images/map.jpg) | ![A question with an answer typed in](docs/images/question.jpg) |

The Map needs answers at least 14 days apart, so a first visit shows an example. Its answers and their themes were written by hand (`scripts/sample_entries.json`); the counts and dates come from the same `compute()` the API uses.

Results so far. "Open model" is Qwen3.5-4B, a small free model running on a laptop. The Anthropic model has not been scored.

| what | scored on | result |
| --- | --- | --- |
| Picking themes, open model | 25 made-up answers | precision 0.82, recall 0.61 |
| The same, keyword program | the same | precision 0.24, recall 0.12 |
| Risk check, phrase lists and open model | 56 made-up sentences, indirect wording | caught 30 of 32, and flagged 5 of the 24 others |
| The same, phrase lists only | the same | caught 2 of 32, and flagged 2 of the 24 others |
| Risk check, phrase lists only | 153 held-out Reddit users, real posts | caught 81 of 91 at risk, and flagged 41 of the 62 others |
| Finding related earlier answers, by meaning (a small model that runs offline) | 61 lookups, 4 held-out made-up people | recall@3 0.72 |
| The same, by shared words (the default) | the same | recall@3 0.39; 3 picked at random average 0.15 |
| Answering a question about earlier answers, open model | 48 questions, the same 4 people | 22 exactly right |

What the numbers say, with the method and the 95% intervals in [docs/EVALS.md](docs/EVALS.md):

- **The risk check needs a model.** The phrase lists miss indirect wording, and on real posts they do no better than flagging everyone. With the open model as a second check most of it is caught, but the two misses are both about suicide.
- **An agent was not worth it.** One that searches step by step got 24 of the 48 questions right, against 22 for one search and one answer. That difference could be chance, and the agent read 8 times as much text, so it is not in the app.
- **A trained classifier learned style, not risk.** Given only words like "been" and "again" it scored about the same, so it is not in the app either.
- **The open model was scored on made-up text only.** Its answers and labels were written for this project.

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
- The model picks themes only from a fixed list of 29 (`src/depthmap/data/codebook.json`), so the same theme has the same name every time and can be counted.
- A reply that breaks the wording rules is asked for once more. A second failure is an error, and nothing is stored.
- The Map puts the person in the middle, eight parts of life around them, and the themes from their answers on each. Every mark on it is one answer, and picking a theme shows the answers behind it.
- The software only sorts and counts. Whether something helped or got in the way, and what leads to what, is marked by the person. A theme is never good or bad by itself.
- Two themes are listed as mentioned together from three shared answers on, and an answer does not count when its question asked for both.
- Each model call leaves a record of its seconds, tokens and outcome, never its text. `GET /admin/stats` sums them up.
- Three limits keep one visitor from using up the model for everyone. An answer the phrase lists flag gets the crisis lines whatever the limits say.
- Storage sits behind one interface with three versions: in memory, SQLite and Postgres. The same tests run on all three.

## Known limits

- The Anthropic model has not been scored. The open model's numbers say nothing about it.
- The eval answers are synthetic. Their labels were written for this project and no clinician has checked them. Most themes have one or two labels, too few to say anything about a single theme.
- The risk check's phrase lists miss most indirect wording (2 of 32). They catch 44 of 44 direct sentences, but the project's own lists were written around those, so that says nothing about new wording. The second check, a model call, is off on the live copy. It has been measured with the open model only, on 142 made-up sentences and no real ones.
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
