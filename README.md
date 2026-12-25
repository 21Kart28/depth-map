# Depth Map

Depth Map is a journal that asks the questions. It asks one specific question at a time, an AI model finds the themes in each answer, and a map shows which themes keep coming back, with a link to every answer behind them.

**Try it: https://depth-map-gray.vercel.app** (type made-up answers only). The free server sleeps when nobody is using it, so the first question can take about a minute.

The live copy runs on a keyword program instead of an AI model, because each model call costs money. Its themes are rough and its reflections are placeholders. With a key, the same code uses an Anthropic model for people who type in an invite code, and stops at a monthly budget in dollars.

![Answering a question on made-up data: the reply, then the Map with one theme opened](docs/images/demo.gif)

| The Map | A question |
| --- | --- |
| ![The Map of a made-up person, with one theme picked and its answers beside it](docs/images/map.jpg) | ![A question with an answer typed in](docs/images/question.jpg) |

The Map needs answers at least 14 days apart, so a first visit shows the Map of a made-up person.

## What the tests showed

All of it is on made-up text, with Qwen3.5-4B, a small free model that runs on a laptop. The Anthropic model has not been scored.

- **A list of danger phrases is not enough.** Of 60 made-up sentences that say plainly that someone is in danger, the phrase lists caught 40, and with the open model as a second check 60. Of 32 that only hint at it, the lists caught 2 and the two together 30. The price is more false alarms on ordinary sentences: 13 of 64, against 8 for the lists alone. The two hints that got past both are about suicide, the worst kind to miss.
- **An agent was not worth it.** To answer questions about earlier answers, an agent that searches step by step got 20 of 48 right, and one search with one model call got 23. A day earlier it was 24 and 22, so neither is clearly better, but the agent read 8 times as much text. The app does one search.
- **The model picks few themes, and most of them are right.** On 25 answers, 24 of the 25 themes it picked were right, but it found only 24 of the 40 it should have. Matching words in the theme names gets 5 of 21 right. Some test answers repeat example sentences from the model's own prompt, and it found 10 of 10 labels there, against 14 of 28 elsewhere. With the examples taken out of the prompt it still found 9 of 10 and 13 of 28, so they do not explain the score. Answers from people outside this project may still score lower.
- **The good theme score hid bad replies.** Nobody had read what the model writes back. On 47 answers it called the person "the user" 31 times. After a change to the prompt it never does, and it no longer asks yes or no questions. But 17 of the 47 replies mostly repeat the answer, before it was 16. By one reading, 6 of 24 replies to new answers get something wrong, before it was 5. They are not good enough for real people yet.

One analysis took 24 seconds (median) on 4 processor cores without a graphics card, too slow for the page. [docs/EVALS.md](docs/EVALS.md) has the method, the intervals, the lookup scores and a run of the phrase lists on real Reddit posts, where they do no better than flagging everyone. [docs/DECISIONS.md](docs/DECISIONS.md) lists what was chosen, what was turned down, and why.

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
