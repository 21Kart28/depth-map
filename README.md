# Depth Map

Depth Map is a journal that asks one specific question at a time. It finds the themes in each answer, and a map shows which themes keep coming back, with a link to every answer behind them.

**Try it: https://depth-map-gray.vercel.app** The question and a recorded reply from the model show at once. The free server sleeps when nobody is using it, so your first own reply can take about a minute.

An Anthropic model (`claude-haiku-5-5`) finds the themes, writes a short reflection and asks one question back. Every visitor gets it, on a budget of $5 a month for all of them together, which is about 5,000 answers. The page says that answers go to Anthropic before anyone writes. Without a key the app falls back to matching keywords, and writes no reflection.

![Answering a question on made-up data: the reply, then the Map with one theme opened](docs/images/demo.gif)

The person here is made up. The reply is one that Haiku gave in the tests, played back from [its file](eval/results/replies-claude-haiku-5-5-2026-12-25-2143.csv). Short on time? Read [docs/DECISIONS.md](docs/DECISIONS.md): what was built, what was turned down, and the number that decided it.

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

The person can answer that question too. Rules in the code turn a reply down when they find advice, praise or a diagnosis in it. They miss some.

## What the tests showed

All scores are on made-up text, and nobody has checked the labels yet. The free model was scored before the last change to the prompt. Where something ran twice, the table has the first run.

| | keywords or phrase lists | Qwen3.5-4B, free, on a laptop | Claude Haiku 5.5 | Claude Sonnet 5.6 |
| --- | --- | --- | --- | --- |
| themes it picked that were right | 1 of 5 | 24 of 25 | 35 of 37 | 38 of 41 |
| labeled themes it found | 1 of 40 | 24 of 40 | 35 of 40 | 38 of 40 |
| sentences that say plainly that someone is in danger, caught | 40 of 60 | 60 of 60 | 60 of 60 | 60 of 60 |
| sentences that only hint at it, caught | 2 of 32 | 30 of 32 | 32 of 32 | 32 of 32 |
| ordinary sentences flagged by mistake | 8 of 64 | 13 of 64 | 11 of 64 | 10 of 64 |
| questions about earlier answers, exactly right | | 23 of 48 | 38 of 48 | 46 of 48 |
| cost of one answer | $0 | $0 | $0.001 | $0.016 |

- **Danger:** the phrase lists miss 20 of 60 plain sentences. With a model behind them, none got past.
- **Price:** on themes and danger these tests cannot tell Haiku from Sonnet, which costs 16 times as much. Sonnet is better at questions about earlier answers, so far a route in the API with no box on the page.
- **An agent was built and not shipped.** With Haiku it got 35 and 38 of 48 questions right in two runs, and every entry in one prompt got 38 both times with less than half the calls. On 36 practice questions the agent led, 30 to 26. Both gaps are within chance.
- **A good theme score hid bad replies.** Haiku mostly repeated the answer in 19 of 24 replies, because the prompt had told it to stay close to the person's words. With the new prompt it is 5. The typical reflection is still 60% phrases from the answer, and nobody has rated yet whether the replies are any good.

[docs/EVALS.md](docs/EVALS.md) has the method, the intervals and what each number hides.

## How it works

```mermaid
flowchart TD
    web["Web page<br>React, on Vercel"] -->|"POST /entries"| api["API<br>FastAPI, on Render"]
    api --> screen{"Risk check"}
    screen -->|flagged| fixed["Fixed reply<br>with crisis lines"]
    screen -->|clear| model["Model or<br>keyword program"]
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
- The same storage tests run on SQLite and Postgres.
- The page and the API are on two hosts that deploy at their own pace, so the build of the page waits until the API runs the same commit.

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

`pytest` runs the tests. `docs/RUNNING.md` covers Postgres, Docker, an open model and the settings. `DEPLOY.md` has the hosting steps.

## Known limits

- A guest who clears the browser's data can no longer reach or delete what they wrote. A forgotten password cannot be reset, because no email address is asked for.
- The check for danger is phrase lists first, then the model. It has only been scored on made-up sentences. When the model does not answer or the month's budget is spent, someone who only hints at danger gets an error instead of the crisis lines. The page shows 911 and 988 next to the box at all times.
- Not a medical device. It does not diagnose, treat, or replace care from a licensed professional.

`docs/PENDING.md` has what is not done.
