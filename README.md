# Depth Map

Depth Map helps a therapist get ready for a session. Clients answer short questions between sessions. Before they meet, the therapist gets one page: what is new, what came up again, and what the client wrote.

**Try the demo: https://depth-map-gray.vercel.app** It has a made-up therapist, Dr. Ortiz, and three made-up clients, and you can look at it from both sides. It needs no account. Saving an answer can take a minute the first time, because the free server sleeps when nobody uses it.

![The page before a session with Maya, a made-up client: what she wants to talk about, what was agreed last time, and her new answers in her own words](docs/brief.png)

| The map | What the client sees |
| --- | --- |
| ![A map with Maya in the middle and the themes of her answers around her, grouped by part of life, with lines between themes that came up in the same answer](docs/map.png) | ![Maya's side: an answer she just saved, its themes, and two buttons to let Dr. Ortiz see it or to keep it](docs/client.png) |

It is a demo. Every client in it is made up, no clinician has reviewed it, and it is not for real client data.

## How an answer travels

1. **The client writes** or speaks an answer to one question. Speech becomes text on their own device.
2. **A danger check** reads it first: phrase lists, then an AI model. If it flags the answer, the client gets a fixed text with crisis lines, and the answer never goes to the therapist.
3. **The model sorts it.** It picks themes from a fixed list of 29, such as "Putting things off" or "Harsh self-talk after a mistake". The client can take off a theme that does not fit.
4. **The client decides.** An answer goes to the therapist only if the client shares it and shares every theme on it. They can take it back at any time, and they see each time the therapist opened the page.
5. **The therapist reads the page** before the session. It counts and quotes. Every number on it opens to the answers behind it.

**The map** has the client in the middle and the themes around them, by part of life. The themes in the shaded area came up again. A line means two themes came up in the same answer. Neither says that something is serious or that one thing causes another.

## What it does not do, and why

- **It does not write back to a client.** A program that answers between two sessions would be a second voice in the therapy.
- **It does not diagnose, score or compare weeks.** It counts answers, and what a count means is for the two people in the room.
- **It does not write a summary.** A summary could say something the client never wrote. The one thing the model words is a short line on what the client wanted, what the other person did and what the client did. It is marked as worded by AI, and the client reads it before they share the answer.
- **It does not make up names for themes.** With a free choice the same thing would be "avoidance" one day and "putting things off" the next, and nothing would add up over weeks.
- **It does not alert the therapist to danger.** Nobody watches the answers as they come in and the check can miss some, so a missing alert would read as "safe". The page says this to both of them.
- **It does not share anything by itself.** An answer about work and about a parent is about the parent too, so sharing "work" alone does not send it.

## How well it works

All test answers are made up and the labels come from this project. Nobody else has checked them. The model is `claude-haiku-5-5` from Anthropic.

| | result | test |
| --- | --- | --- |
| themes it picked that were right | 35 of 37 | 25 answers. Matching keywords got 1 of 5 |
| themes it should have found, and did | 35 of 40 | the same answers |
| answers that show danger, caught | 45 of 45 | 130 answers that were not used to choose the prompt |
| ordinary answers flagged by mistake | 7 of 85 | the same answers |
| themes that should show as coming back, and did | 19 of 29, and no wrong one | the answers of 10 people over 6 to 8 weeks |

So the themes on a map are mostly right, and about a third of what comes back is still missing. 45 of 45 does not mean that it catches everything: with a test this small, up to 1 in 13 could get past. The line on what each person wanted and did has not been tested. [docs/EVALS.md](docs/EVALS.md) has the method, the other models and what each number hides.

## Why I built it

I want this to become a tool for therapists and other clinicians. They need a good picture of a client, and most of what would fill it in happens between sessions. If a client's answers are in one place, sorted by theme, with what the person wrote one click away, a therapist might find what matters sooner. Nobody has tested that.

I started with a journal, because a page for a therapist is only as good as the answers in it. People who have that journal keep it. New people get the version for therapists.

Three choices were settled by a test. Haiku sorts themes about as well as Sonnet for a sixteenth of the price. A model behind the phrase lists catches the danger they miss: alone they caught 40 of 60 plain sentences. And for questions about earlier answers, one plain prompt did about as well as an agent with up to four steps, with less than half the calls, so I left the agent out. [docs/DECISIONS.md](docs/DECISIONS.md) has the rest, with what was turned down.

Next, a clinician has to read the questions, the themes, the crisis reply and the rules for sharing, a lawyer has to read the texts, and the companies that store or read the answers have to agree to handle health records. Until then a therapist cannot invite real clients on the live site.

## How it is built

```mermaid
flowchart TD
    web["Web page<br>React and TypeScript, on Vercel"] -->|"an answer"| api["API<br>FastAPI, on Render"]
    api --> screen{"Danger check"}
    screen -->|flagged| fixed["Fixed text<br>with crisis lines"]
    screen -->|clear| model["Model picks themes<br>from a fixed list"]
    fixed --> db[("Postgres<br>on Neon")]
    model --> db
    db --> rule{"Shared by the client,<br>with every theme on it?"}
    rule -->|yes| page["The therapist's page:<br>brief, map, answers"]
    rule -->|no| own["Only the client sees it"]
```

- **The sharing rule is in one file,** [`src/depthmap/sharing.py`](src/depthmap/sharing.py). Every count, quote, line and date on the therapist's page is made after it, so none can come from an answer the client keeps. Four test files try to get around it.
- **The danger check runs before anything else.** Every error on an answer has the crisis lines in it too.
- **The evals are part of the tests.** `pytest` fails when a prompt has changed and was not scored again, or when the newest scores are clearly worse.
- **One set of SQL files for each database,** SQLite on your machine and Postgres on the site. They run by themselves when the app starts.
- **Each model call leaves a record** of its seconds, tokens and cost, never its text. A budget of $5 a month stops the spending.
- **Speech to text runs in the browser,** so no sound leaves the device.
- **The page waits for the API.** They are on two hosts, and a new page on an old API once stored answers under the wrong person in a trial. So the build of the page waits until the API runs the same commit.

## Run it

Needs Python 3.11+ and Node. Without an API key everything runs offline, with a keyword program in place of the model.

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

`pytest` and `npm test` run the tests. [docs/RUNNING.md](docs/RUNNING.md) covers Postgres, Docker, an open model and the settings. [DEPLOY.md](DEPLOY.md) has the hosting steps.

## Limits

- **Not for real client data.** There is no agreement with the companies that store or read the answers, and no lawyer has read the texts. Inviting real clients is switched off.
- **No clinician has reviewed any of it,** and no therapist uses it.
- **The danger check has only been scored on made-up sentences.** When the model does not answer, someone who only hints at danger gets an error with the crisis lines in it, not the full fixed text.
- **Nothing checks that a therapist's account belongs to a therapist.**
- **A client cannot mark what helped or link two themes yet.** The marks and links in the demo were made up with the people in it.
- **A forgotten password cannot be reset,** because no email address is asked for.
- **Not a medical device.** It does not diagnose, treat, or replace care from a licensed professional.

[docs/PENDING.md](docs/PENDING.md) has what is not done.

MIT license. The published phrases of the Suicide Risk Lexicon in `src/depthmap/data/lexicon.json` are under Apache-2.0.
