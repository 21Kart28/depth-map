# Depth Map

Depth Map asks one specific question at a time, finds the themes in each answer, and shows which themes keep coming back over the weeks, with a link to every answer behind them.

**Try it: https://depth-map-gray.vercel.app** (type made-up answers only). The free server sleeps when nobody is using it, so the first question can take about half a minute.

The live copy runs on a keyword program instead of an AI model, because it has no login and anyone could spend the API key. Its themes are rough and its reflections are placeholders. With a key, the same code uses an Anthropic model.

| The Map | A question |
| --- | --- |
| ![The Map of a made-up person, with one theme picked and its answers beside it](docs/images/map.jpg) | ![A question with an answer typed in](docs/images/question.jpg) |

The Map needs answers at least 14 days apart, so a first visit shows an example. Its answers and their themes were written by hand (`scripts/sample_entries.json`); the counts and dates come from the same `compute()` the API uses.

Results so far, all on made-up text and all from the offline keyword program. The real model has not been scored.

| what | result |
| --- | --- |
| Picking themes, 25 labeled answers | precision 0.15, recall 0.12 |
| Risk check, published phrase lists | caught 11 of 44 direct sentences, 0 of 32 indirect ones |
| Risk check, with this project's own lists added | caught 2 of the 32 indirect ones (the lists were written around the direct ones) |
| Finding related earlier answers, 16 lookups | recall@3 0.23; 3 picked at random average 0.17 |

## How it works

```mermaid
flowchart TD
    web["Web page<br>React, on Vercel"] -->|"POST /entries"| api["API<br>FastAPI, on Render"]
    api --> screen{"Risk check"}
    screen -->|flagged| fixed["Fixed reply<br>with crisis lines"]
    screen -->|clear| earlier["Up to 3 earlier answers<br>with the most shared words"]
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
- Storage sits behind one interface with three versions: in memory, SQLite and Postgres. The same tests run on all three.

## How the evals work

### Themes

`eval/themes.json` holds 25 made-up answers, each labeled with the themes it should get, 40 labels in all. `eval/run_themes.py` sends every answer through `POST /entries` and compares. Precision is the share of picked themes that were right, and recall is the share of labeled themes that were found.

Run on 2026-12-24 on one machine, with the keyword program and the labels in this repo: **precision 0.15 (5 of 33), recall 0.12 (5 of 40)**. The keyword program is a stand-in that matches words in a theme's name, so this is a baseline to compare a model with. The set has not been run on the real model.

<details>
<summary>Every theme</summary>

| code | labeled | picked | right | precision | recall |
| --- | --- | --- | --- | --- | --- |
| holding-back | 3 | 4 | 1 | 0.25 | 0.33 |
| seeking-reassurance | 2 | 1 | 0 | 0.00 | 0.00 |
| withdrawing-after-conflict | 1 | 2 | 0 | 0.00 | 0.00 |
| anticipating-rejection | 3 | 1 | 0 | 0.00 | 0.00 |
| caretaking-at-cost | 1 | 0 | 0 | n/a | 0.00 |
| wanting-acknowledgment | 1 | 0 | 0 | n/a | 0.00 |
| putting-off-task | 1 | 0 | 0 | n/a | 0.00 |
| distracting-from-feeling | 1 | 2 | 0 | 0.00 | 0.00 |
| avoiding-person | 1 | 1 | 0 | 0.00 | 0.00 |
| avoiding-decision | 1 | 1 | 0 | 0.00 | 0.00 |
| replaying-conversation | 1 | 0 | 0 | n/a | 0.00 |
| rehearsing-failure | 1 | 0 | 0 | n/a | 0.00 |
| self-criticism-after-mistake | 1 | 2 | 0 | 0.00 | 0.00 |
| friendships | 2 | 0 | 0 | n/a | 0.00 |
| work-or-school | 4 | 5 | 1 | 0.20 | 0.25 |
| routine-and-sleep | 1 | 0 | 0 | n/a | 0.00 |
| activity-dropped-or-resumed | 2 | 1 | 0 | 0.00 | 0.00 |
| wanting-change | 2 | 0 | 0 | n/a | 0.00 |
| reasons-to-stay | 1 | 0 | 0 | n/a | 0.00 |
| went-well | 4 | 8 | 2 | 0.25 | 0.50 |
| own-contribution | 3 | 1 | 0 | 0.00 | 0.00 |
| naming-a-need | 1 | 1 | 1 | 1.00 | 1.00 |
| naming-a-feeling | 1 | 0 | 0 | n/a | 0.00 |
| mixed-feelings | 0 | 1 | 0 | 0.00 | n/a |
| noticing-the-body | 1 | 0 | 0 | n/a | 0.00 |
| reconsidering | 0 | 0 | 0 | n/a | n/a |
| getting-support | 0 | 1 | 0 | 0.00 | n/a |
| self-kindness | 0 | 0 | 0 | n/a | n/a |
| personal-value | 0 | 1 | 0 | 0.00 | n/a |
| all codes (micro) | 40 | 33 | 5 | 0.15 | 0.12 |

`n/a` means the theme was never picked.

</details>

### Earlier answers

Before each analysis the app looks up to 3 of the same person's earlier answers to show the model. Offline it compares the words two answers share and knows nothing about meaning. `eval/run_retrieval.py` checks that lookup on 32 made-up answers in `eval/retrieval.json`. 22 of them are looked up against the ones before them: 16 have an earlier answer about the same ongoing situation and 6 have none.

| shown to the model | recall@3 | precision@3 | MRR@3 | shown something when nothing was relevant |
| --- | --- | --- | --- | --- |
| most shared words (the app) | 0.23 | 0.15 | 0.31 | 6 of 6 |
| the 3 newest | 0.03 | 0.02 | 0.03 | 6 of 6 |
| best possible | 0.98 | 0.58 | 1.00 | 0 of 6 |

Recall@3 is the share of the relevant answers that made it into the 3 shown, and precision@3 is the share of the 3 places that held a relevant one. MRR@3 is 1 when the first answer shown is relevant, 1/2 when it is the second, 1/3 when it is the third, and 0 when none is.

Picking 3 at random averages recall@3 0.17, and on only 16 lookups it does as well as the app about one time in five, so this does not show that the lookup beats chance. The 3 newest do badly partly because this set rarely puts two answers about one situation close together. The similarity threshold of 0.3 lets through 89% of all pairs here (441 of 496), and 99% (297 of 300) of the pairs in the theme set, so it filters out almost nothing: words like "I" and "the" are enough to pass it.

## Known limits

- The real model has not been scored, so there is no accuracy number for it.
- The eval answers are synthetic. Their labels were written for this project and no clinician has checked them. Most themes have one or two labels, too few to say anything about a single theme.
- The risk check's phrase lists miss most indirect wording. The table has the counts from `eval/run_safety.py`, on made-up sentences. The project's own lists were written around the direct ones, so 44 of 44 says nothing about new wording. The published lexicon has no lists for harm to others or acute incapacity, which are 18 of the 44; it catches 11 of the other 26. The second check, a model call, is off on the live copy and has not been measured.

  | phrase lists | direct sentences | held-out indirect sentences |
  | --- | --- | --- |
  | published Suicide Risk Lexicon only (`--published`) | 11 of 44 | 0 of 32 |
  | with the lists written for this project | 44 of 44 | 2 of 32 |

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
