# Depth Map

Depth Map is a journal that asks one question at a time and shows which themes keep coming back, with every answer behind them.

**Try it: https://depth-map-gray.vercel.app** You can answer without an account, or make one with a name and a password to keep your Map on every device. The free server sleeps when nobody is using it, so your first reply can take about a minute.

![Answering a question on made-up data: the reply, then the Map with one theme opened](docs/images/demo.gif)

FastAPI, React and Postgres, with `claude-haiku-5-5` from Anthropic behind it. On made-up test answers:

- **Themes:** 35 of the 37 it picked were right, and it found 35 of 40. Matching keywords got 1 of 5 right.
- **Danger:** it caught all 45 answers that show someone is in danger, and flagged 7 of 85 ordinary ones by mistake. Those get a fixed reply with crisis lines, never one written by a model.
- **An agent that was left out:** one plain prompt answered questions about earlier answers about as well, with less than half the calls.

No clinician has read it and nobody has rated the replies yet. [docs/EVALS.md](docs/EVALS.md) has the method and what each number hides, and [docs/DECISIONS.md](docs/DECISIONS.md) what was turned down and why.

| The Map | A question |
| --- | --- |
| ![The Map of a made-up person, with one theme picked and its answers beside it](docs/images/map.jpg) | ![A question with an answer typed in](docs/images/question.jpg) |

The person here is made up. A theme needs 3 answers over at least 14 days to count as coming back, so a first visit shows this Map as an example.

## Why I built it

I want this to become a tool for therapists and other clinicians. They need a good picture of a patient, and most of what would fill it in happens between sessions. If a patient's answers are in one place, sorted by theme, with what the person wrote one click away, a therapist can find what matters and help sooner.

I started with the journal, because a report for a therapist is only as good as the answers in it. The person who writes can print a one-page summary of the Map and take it along. There is also a first view for therapists, which you can try with made-up patients: a patient picks which themes to share, the therapist reads a Map of those and nothing else, and the patient sees every time it was opened. No therapist uses Depth Map yet, and sharing between real accounts is switched off until a clinician has reviewed it.

What I decided, and why:

- **The Map counts and does not interpret.** Every theme opens to the answers behind it, so anyone can check it. Whether something helped or got in the way is for the person to say.
- **The model picks from a fixed list of themes.** If it could make up names, the same thing would be "avoidance" one day and "putting things off" the next, and nothing would add up over weeks.
- **An answer that shows danger gets fixed text, not a reply from a model.** I cannot check in advance what a model would say. The check in front of it can miss some.
- **I planned an agent and left it out.** It searched earlier answers in up to four steps, and one plain prompt did about as well with less than half the calls.
- **Every visitor gets the real model.** Matching keywords got 1 of 5 themes right, which shows nobody what the app does. A budget of $5 a month keeps that affordable.
- **An answer goes to the therapist only if every theme on it is shared.** An answer about work and about a parent is about the parent too, so sharing "work" alone does not send it.

Next, a clinician has to read the crisis reply, the questions, the themes and the rules for sharing. After that the view for therapists can open for real accounts.

## What the model writes back

One of the better replies by Haiku, to a made-up answer. [All 27 of that run](eval/results/new-replies-claude-haiku-5-5-2026-12-25-2130.csv) are saved.

> **Answer:** Had a swim for the first time since summer. Only eight lengths, but nobody could ask me anything while my head was under.
>
> **Reflection:** You got back in the water for the first time since summer, and under the surface nobody could ask you anything.
>
> **Question back:** What was it like to have nobody able to ask you anything for those eight lengths?

The person can answer that question too, up to twice in a row. Rules in the code turn down a reply with advice, praise or a diagnosis in it, and they miss some.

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

- The risk check runs before anything else: phrase lists, then a model. A flagged answer never reaches the model that writes reflections, and its reply is fixed text.
- The model picks themes only from a fixed list of 29 (`src/depthmap/data/codebook.json`), so the same theme has the same name every time and can be counted.
- A reply that breaks the wording rules is asked for once more. A second failure is an error, and nothing is stored.
- The Map only counts. Whether something helped or got in the way, and what leads to what, is marked by the person.
- Each model call leaves a record of its seconds, tokens and outcome, never its text.
- The page and the API are on two hosts, so the build of the page waits until the API runs the same commit.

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

`pytest` runs the tests. [docs/RUNNING.md](docs/RUNNING.md) covers Postgres, Docker, an open model and the settings. [DEPLOY.md](DEPLOY.md) has the hosting steps.

## Known limits

- A guest who clears the browser's data can no longer reach or delete what they wrote. A forgotten password cannot be reset, because no email address is asked for.
- The check for danger is phrase lists first, then the model. It has only been scored on made-up sentences. When the model does not answer or the month's budget is spent, someone who only hints at danger gets an error with the crisis lines in it, not the full fixed reply. The page shows 911 and 988 next to the box at all times.
- Not a medical device. It does not diagnose, treat, or replace care from a licensed professional.

[docs/PENDING.md](docs/PENDING.md) has what is not done.

MIT license. The published phrases of the Suicide Risk Lexicon in `src/depthmap/data/lexicon.json` are under Apache-2.0.
