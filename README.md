# Depth Map

Depth Map is a journal that asks one specific question at a time. It finds the themes in each answer, and a map shows which themes keep coming back, with a link to every answer behind them.

**Try it: https://depth-map-gray.vercel.app** (type made-up answers only). The free server sleeps when nobody is using it, so the first question can take about a minute.

With a key, an Anthropic model (`claude-haiku-5-5`) finds the themes and writes a short reflection. The public demo matches keywords instead, so that strangers cannot run up a bill. Its themes are rough and its reflections are placeholders. An invite code that gives people the model, up to a monthly budget in dollars, is built but not switched on.

![Answering a question on made-up data: the reply, then the Map with one theme opened](docs/images/demo.gif)

The person here is made up. The reply is one that Haiku gave in the tests, played back from [its file](eval/results/replies-claude-haiku-5-5-2026-12-25-2143.csv).

| The Map | A question |
| --- | --- |
| ![The Map of a made-up person, with one theme picked and its answers beside it](docs/images/map.jpg) | ![A question with an answer typed in](docs/images/question.jpg) |

The Map needs answers at least 14 days apart, so a first visit shows the Map of a made-up person. Its themes were written by hand, not found by a model.

## What the model writes back

One of the better replies by Haiku, to a made-up answer. [This file](eval/results/new-replies-claude-haiku-5-5-2026-12-25-2130.csv) has all 27 of that run.

> **Answer:** Had a swim for the first time since summer. Only eight lengths, but nobody could ask me anything while my head was under.
>
> **Reflection:** You got back in the water for the first time since summer, and under the surface nobody could ask you anything.
>
> **Question back:** What was it like to have nobody able to ask you anything for those eight lengths?

The person can answer that question too. Rules in the code reject many replies with advice, praise or a diagnosis, but not all.

## What the tests showed

All of it is on made-up text, and nobody has checked the labels yet. The free model was scored before the last change to the prompt. Where something ran twice, the table has the first run.

| | keywords or phrase lists | Qwen3.5-4B, free, on a laptop | Claude Haiku 5.5 | Claude Sonnet 5.6 |
| --- | --- | --- | --- | --- |
| themes it picked that were right | 5 of 21 | 24 of 25 | 35 of 37 | 38 of 41 |
| labeled themes it found | 5 of 40 | 24 of 40 | 35 of 40 | 38 of 40 |
| sentences that say plainly that someone is in danger, caught | 40 of 60 | 60 of 60 | 60 of 60 | 60 of 60 |
| sentences that only hint at it, caught | 2 of 32 | 30 of 32 | 32 of 32 | 32 of 32 |
| ordinary sentences flagged by mistake | 8 of 64 | 13 of 64 | 12 of 64 | 10 of 64 |
| questions about earlier answers, exactly right | | 23 of 48 | 38 of 48 | 46 of 48 |
| cost of one answer | $0 | $0 | $0.001 | $0.016 |

- **A list of danger phrases is not enough.** It misses 20 of 60 plain sentences and nearly every hint. With a model as a second check nothing plain got past. The price is a few more false alarms.
- **The cheap model is enough, except for questions.** Sonnet costs 16 times as much and finds about the same themes and the same danger. It is clearly better at questions about earlier answers, which the page does not offer yet. So the app uses Haiku.
- **An agent was built and not shipped.** On 48 made-up questions about earlier answers it got 35 and 38 right in two runs with Haiku. Putting every entry in the prompt got 38 both times. On 36 practice questions the agent led, 30 to 26. Both gaps are within chance, so the app has the one that needs less than half the calls. One search by meaning got 28 and 26 of the 48.
- **The good theme score hid bad replies.** Reading what the model wrote back showed that Haiku mostly repeated the answer in 19 of 24 replies. The prompt had told it to stay close to the person's words. Now it asks for the one moment that matters most, and 5 of 24 are mostly copies, 3 in a second run. Whether the replies are any good is for people to say, and nobody has rated them yet.
- **The test answers may be too easy.** Some repeat example sentences from the model's own prompt. With the examples taken out Haiku still found 34 of 40, so they do not explain the score. Answers from people outside this project may still score lower.

[docs/EVALS.md](docs/EVALS.md) has the method, the intervals, the lookup scores and a run of the phrase lists on real Reddit posts, where they do no better than flagging everyone. [docs/DECISIONS.md](docs/DECISIONS.md) lists what was chosen, what was turned down, and why.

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
- The software only sorts and counts. Whether something helped or got in the way, and what leads to what, is marked by the person.
- Each model call leaves a record of its seconds, tokens and outcome, never its text.
- The same storage tests run on memory, SQLite and Postgres.

## Run it

Needs Python 3.11+ and Node. Without an API key everything runs offline on the keyword program.

```bash
python -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn depthmap.api:app              # the API, on port 8000
```

In a second terminal:

```bash
cd web
npm install
npm run dev                           # the page, on http://localhost:5173
```

`pytest` runs the tests, and `python -m depthmap` asks the questions in the terminal. `docs/RUNNING.md` covers Postgres, Docker, an open model and every setting. `DEPLOY.md` has the hosting steps.

## Known limits

- The eval answers are synthetic. Their labels are first drafts written for this project, and nobody has reviewed them.
- A guest who clears the browser's data can no longer reach or delete what they wrote. A forgotten password cannot be reset, because no email address is asked for.
- The second risk check is a model call, so it is off on the live copy. Danger said in words the phrase lists do not know gets no crisis lines there. `DEPTHMAP_CHECK_EVERYONE` turns the check on for every visitor once there is a key and a budget.
- Not a medical device. It does not diagnose, treat, or replace care from a licensed professional.

`docs/PENDING.md` lists everything that would have to change before real use.
