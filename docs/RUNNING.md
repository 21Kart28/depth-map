# Running Depth Map

Needs Python 3.11+. An Anthropic API key is optional.

```bash
python -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
export ANTHROPIC_API_KEY=your-key     # PowerShell: $env:ANTHROPIC_API_KEY = "your-key"
python -m depthmap
```

To keep entries in PostgreSQL instead, start the database from `docker-compose.yml` and point `DEPTHMAP_DATABASE_URL` at it:

```bash
docker compose up -d db
export DEPTHMAP_DATABASE_URL=postgresql://depthmap:depthmap@localhost:5432/depthmap
```

The tables are made, or brought up to date, the first time the app opens the database. Each file in `src/depthmap/migrations/sqlite/` or `src/depthmap/migrations/postgres/` runs once, in name order, and is recorded in a `schema_migrations` table. With `DEPTHMAP_TEST_DATABASE_URL=postgresql://depthmap:depthmap@localhost:5432/depthmap_test` set, `pytest` runs every storage test against Postgres as well; the compose file creates that database and the tests empty it. Without the variable those cases are skipped.

To run the API and Postgres in containers instead, with Docker installed:

```bash
docker compose up --build
python scripts/smoke.py
```

The API is then at `http://localhost:8000`. The smoke script checks it end to end: health, the database, the next question, a guest, one clear and one flagged answer, an account, the entry list, the Map and deleting it all. It uses only the standard library and takes another base URL as its argument. The container reads every setting from environment variables; `.env.example` lists them all. It uses the offline provider unless `ANTHROPIC_API_KEY` is set in the shell that runs `docker compose`. `DEPLOY.md` has the steps to put the same image on Render.

The web app in `web/` (React, TypeScript, Vite) shows one question, sends the answer, and shows the analysis or the fixed reply, then the Map. With the API running and Node installed (CI uses Node 24):

```bash
cd web
npm install
npm run dev        # http://localhost:5173
npm test
```

It calls the API at `VITE_API_URL`, `http://localhost:8000` unless `web/.env.local` says otherwise. The first answer someone sends, or an invite code, makes a guest, and the browser keeps that guest's secret token in local storage. Opening the page stores nothing. A guest can become an account with a name and a password, and "Your data" at the bottom of the page downloads or deletes what is stored.

It asks one question at a time until you type `q`, each one after a framing sentence. Entries are saved in `depthmap.db`, a SQLite file in the folder you run it from (`DEPTHMAP_DB_PATH` moves it), so they are still there the next time you start it. The next question is the one you've answered least among those the rules allow: never two `disclosure` questions in a row, never two from the same domain in a row, and none marked `clinician_gated`. Ties go to whichever comes first in `src/depthmap/data/questions.v2.json`. Pass `--question-id well-01` (or any other id in that file) to start with a different question.

The key can also go in a `.env` file in the folder you run it from. Without a key, or with `DEPTHMAP_PROVIDER=fake`, it runs offline on a fake provider that builds its reply from your answer; the first line it prints says which provider is active. `DEPTHMAP_MODEL` picks the model. `DEPTHMAP_QUESTION_BANK=v1` switches back to the first bank in `questions.json`, which has no framing sentences and only the least-answered rule.

The same loop is available over HTTP:

```bash
uvicorn depthmap.api:app
```

`GET /questions/next` returns the next question (the first one without a token, the person's own next one with it). `POST /entries` takes `{"question_id": "...", "response": "..."}` and returns the stored entry with its analysis. To answer the question at the end of a reply, send `follow_up_to` with that entry's id instead of `question_id`. The new entry keeps the `question_id` its chain began with, has the question that was asked as its `question_text`, and names the earlier entry in `follow_up_to`, in the export too. An id that is not the person's own is a 404. An entry with nothing to answer is a 409: a flagged one, or one from the keyword program, which ends every reply with the same line. So is a third follow-up in a row; the next question then has to come from the bank. An answer that is turned away like this still goes through the risk check, and the error carries the crisis lines when it is flagged. On the Map, an answer and its follow-ups count as one towards the 3 answers that a theme or a pair of themes needs. `GET /entries` lists the person's entries newest first. "Guests and accounts" below says who the person is. `GET /usage` returns two numbers, how many guests and accounts have answered and how many answers there are, without the smoke script's. `POST /feedback` stores a note about the app itself. `GET /admin/stats` gives sessions, answers and feedback per day to whoever sends the token in `DEPTHMAP_ADMIN_TOKEN`. Every answer goes through a risk check before anything else: the phrase lists in `src/depthmap/data/lexicon.json`, then a separate model call that is on with the Anthropic provider and off with the fake one (`DEPTHMAP_RISK_CLASSIFIER` overrides that). A flagged answer is never analyzed. It is stored with what the check found, and the reply is the fixed text in `safe_response.json` with the crisis lines in `crisis_resources.json`; `DEPTHMAP_REVIEW_LATENCY` and `DEPTHMAP_EMERGENCY_INSTRUCTIONS` fill in the two parts a clinician sets. Before an analysis is stored, its wording is checked against the patterns in `src/depthmap/data/banned_terms.json` (advice, diagnosis words, reassurance, praise, dates that are not in the answer); if a reply fails, the model is asked once more, and a second failure returns a 502. Before a new answer is analyzed, the model is shown up to `DEPTHMAP_RETRIEVAL_K` (3) of the same client's earlier answers, with their dates. For a follow-up, the answer it is about takes one of those places. With 0, no earlier answer is sent, not even that one. They are the ones that share the most words with it, where a word counts more the fewer answers it is in (TF-IDF), and they need a score of at least `DEPTHMAP_RETRIEVAL_THRESHOLD` (0.08). With `DEPTHMAP_EMBEDDING_PROVIDER=local` a small sentence model on this machine compares meaning instead (see "Lookup by meaning"). `openai` and `voyage` do the same through a hosted service, which then receives every answer. `GET /map` (or `python -m depthmap --map`) lists the themes that came up in at least 3 of a client's entries spanning at least 14 days, each with its entries and the first part of each answer. `POST /map/actions` records what a person did to a theme (`mark`, `link`, `unlink`, `rename`, `retire`, `add`, `acknowledge` or `merge`), and the Map replays those actions in order. A browser may call the API only from the addresses in `DEPTHMAP_CORS_ORIGINS`, comma separated, which is `http://localhost:5173` (the web app's dev server) by default. The interactive docs are at `http://127.0.0.1:8000/docs`. The server reads and writes the same `depthmap.db`.

## Questions about earlier answers

```bash
curl -X POST localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "What came of the call with my landlord?"}'
python -m depthmap --ask "What came of the call with my landlord?"
```

The reply is a short `answer` and the `entries` it rests on, or an empty list when none settles the question. The app shows the model every entry of that person, up to 40 entries and 20,000 characters, and the model has to name the ones it used. Someone with more than that gets only the 5 entries closest to the question. An answer that needs more than those 5, such as a count, then comes out incomplete, and the reply does not say so. A reply that names an entry it was not shown, or breaks the wording rules, is asked for once more, and a second failure is a 502. The question goes through the same risk check as an answer. When it is flagged, it is stored and the fixed reply comes back.

Past those limits it works much better with lookup by meaning (below) than by shared words, because a question rarely uses the words of the answer. The keyword program only lists entries that share a word with the question. The web page has no box for this yet.

## Lookup by meaning

```bash
pip install -e ".[local]"
python scripts/get_model.py           # 23.5 MB, into models/
```

Then set `DEPTHMAP_EMBEDDING_PROVIDER=local`. The model is all-MiniLM-L6-v2 (Apache-2.0) in a smaller form with 8-bit numbers. It turns each answer into a vector, a list of 384 numbers, and answers about similar things get vectors that point the same way. It needs no key and sends nothing anywhere. It reads the first 256 word pieces of an answer, about 200 words.

Each stored vector keeps the name of the model that made it, and only vectors from the current model are compared. Answers stored before the switch have no such vector and are not found.

## An open model on this machine

`DEPTHMAP_PROVIDER=local` sends every prompt to a model server on your own machine, so no key is needed, nothing is paid for and no answer leaves it. The free model in the README's table is Qwen3.5-4B (Apache-2.0) on [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13368), with the 2.9 GB file `Qwen3.5-4B-Q4_K_M.gguf` from [Hugging Face](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF). It took 4 GB of memory on the graphics card.

```bash
llama-server -m Qwen3.5-4B-Q4_K_M.gguf --alias qwen3.5-4b --port 8080 --ctx-size 24576 --parallel 2 --reasoning off
export DEPTHMAP_PROVIDER=local
python -m depthmap
```

`DEPTHMAP_LOCAL_URL` and `DEPTHMAP_MODEL` point the app at another address or model. The server has to accept a JSON schema in `response_format` on `/v1/chat/completions`. The risk check's second half is on with this provider, as with Anthropic.

## Guests and accounts

Every answer belongs to a person, and the server decides who is asking from a token in the `Authorization` header. The command line app has no tokens; it reads its own database directly.

```bash
curl -X POST localhost:8000/guests -H "Content-Type: application/json" -d '{}'
curl localhost:8000/entries -H "Authorization: Bearer the-token-from-the-reply"
```

| route | what it does |
| --- | --- |
| `POST /guests` | a new guest and their token, which never expires |
| `POST /accounts` | a new account from `username`, `password` and maybe `invite_code`; with a guest's token the guest becomes the account and keeps the answers |
| `POST /me/invite` | `invite_code`, for a guest or an account that has none yet; the answers stay |
| `POST /sessions` | sign in with `username` and `password`, for a token that lasts 30 days |
| `DELETE /sessions` | end this token |
| `GET /me`, `GET /me/export` | who the token belongs to; everything they wrote and did, with each analysis |
| `DELETE /me/answers`, `DELETE /me` | delete all answers, feedback and theme actions; the same and the person too |

A username is 3 to 30 letters, digits, `_` or `-`, and capitals make no difference. A password has 15 to 200 characters, because [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) calls anything shorter weak without a second factor. It is stored as a scrypt hash with one of the [settings OWASP lists](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). There is no email address, so a forgotten password cannot be reset. Of a token only the SHA-256 is stored.

With `DEPTHMAP_INVITE_CODE` set, only guests and accounts that have given that code get the provider in the settings; everyone else gets the keyword program. `GET /health` names the provider that someone without an account gets, and as `risk_check` the one that reads their answers for danger.

`DEPTHMAP_CHECK_EVERYONE=true` adds the second half of the risk check for those people: the provider in the settings reads each answer the phrase lists let through, and the keyword program still writes the reply. When the model does not answer, the answer is refused with a 502 and not stored, as for everyone else. With Anthropic it needs a budget, and it stops once the month's spending reaches half of it; after that the phrase lists check alone, and `/health` still names Anthropic. What a guest wrote is never shown to the model later, even when they give the invite code afterwards.

When an answer is flagged that cannot be stored, because the token is missing or expired, the question is gone or the database is down, the fixed reply cannot be sent, since it says "Your entry is saved". The error then also has `emergency`, `resources_intro` and `resources`, the crisis lines from that reply, for the page to show.

## What each model call took

Every call to a model leaves one row in the `model_calls` table: which step it was for, the model, the seconds, the tokens in and out, and whether it replied, refused or failed. The row has the id of the person, so it goes when they delete themselves, and no text from the answer. The same line goes to the log, without the id. `GET /admin/stats` adds the newest 2,000 up per step: how many calls and failures, how many answers needed a second call, the median and 95th percentile of the seconds, the tokens, and the dollars when the model's price is in `src/depthmap/trace.py`.

## Limits

`POST /entries` and `POST /ask` share four limits. Going over one is a 429, and nothing is stored.

- 30 answers or questions in ten minutes from one client address (`DEPTHMAP_RATE_LIMIT_CLIENT`). It goes by address, because anyone can become a new guest at any time.
- 100 in ten minutes from everyone (`DEPTHMAP_RATE_LIMIT_TOTAL`). It holds even when someone keeps changing address. The cost is that one person with many addresses can use it up for everyone.
- 200 a day that reach the model (`DEPTHMAP_DAILY_MODEL_ANSWERS`), counted in the database so a restart does not reset it. It is off when everything runs offline, and the checks that `DEPTHMAP_CHECK_EVERYONE` adds do not count. A day starts at 00:00 UTC.
- A budget for the month in dollars (`DEPTHMAP_MONTHLY_BUDGET`), off unless it is set. It adds up the tokens of each call at the prices in `src/depthmap/trace.py`. `DEPLOY.md` says how far answers in flight can go over it.

Signing in, making an account and giving an invite code share their own: 10 tries in ten minutes from one address, 10 for one username, 100 from everyone. At most 4 passwords are hashed at once and the next one gets a 503, because each takes 16 MB.

At most 20 answers wait for the model at the same time; the next one gets a 503. That keeps threads free, so a flagged answer never waits behind the model.

The first two limits are counted in memory, so a restart clears them. One address can use up the day's 200 in about an hour, and a failed analysis counts as one. The phrase lists run whatever the limits say: a flagged answer still gets the fixed reply with the crisis lines, and is stored. When the day's model answers are used up, an answer the lists let through is refused and not analyzed, because the model half of the risk check could not look at it.

## The evals

These run offline, need no key and print a table:

```bash
python eval/run_themes.py
python eval/run_safety.py
python eval/run_retrieval.py              # add --held-out for the people kept aside
```

`eval/run_risk_baseline.py` compares the phrase lists with a small trained model. It needs scikit-learn, which the app does not, and Python 3.12 or newer:

```bash
pip install -e ".[eval]"
python eval/run_risk_baseline.py
```

`eval/cssrs.py` makes the same comparison on the Reddit C-SSRS dataset, 500 users labeled by psychiatrists. Those posts are real people writing about suicide, so download the [file](https://zenodo.org/records/2667859) to a folder outside any git repository; the script refuses it otherwise. It prints only counts and scores.

```bash
python eval/cssrs.py path/to/500_Reddit_users_posts_labels.csv
```

Four scripts can score a real model. With a key, each run spends money and sends the made-up cases to Anthropic. Commit your code first, so the commit in the result file is the code that ran, and set `ANTHROPIC_API_KEY` as above. With `DEPTHMAP_PROVIDER=local` they score the model on your machine instead, for free.

```bash
python eval/run_themes.py --real           # up to 50 model calls
python eval/run_safety.py --classifier     # about 150 model calls
python eval/run_replies.py                 # about 30 model calls: replies to 28 answers that are not for choosing a prompt
```

The themes run makes one risk check call and one analysis call for each of the 25 answers. With `--no-examples` it takes the example answers out of the prompt first, to show how much the score leans on them; the app's prompt stays as it is. It also saves a sheet, `replies-*.csv`, with what the model wrote back to each answer. Two people rate a copy each with 0 or 1, without seeing the other's, and `python eval/rate_replies.py mine.csv theirs.csv` counts how often each rule held and how far the two agree. The safety run calls the model only on the sentences the phrase lists let through. A reply that fails its checks is asked for once more, so the most either can make is double. `DEPTHMAP_MODEL` picks the model.

`eval/run_ask.py` scores four ways to answer questions about earlier entries, on 84 made-up questions in `eval/questions.json`. One of the four is an agent, `eval/ask_steps.py`, which is not in the app. It needs the lookup model as well:

```bash
python scripts/get_model.py
python eval/run_ask.py                     # about 250 model calls; --held-out for the people kept aside, about 350
python eval/run_ask.py --held-out --only everything    # only the way the app does it, about 50
```

Each writes a file such as `eval/results/themes-claude-haiku-5-5-2026-12-24-1430.md` with the date, commit, model, prompt versions and table, ready to commit. The time is in the name, so a later run does not replace it. `-dirty` after the commit means there were uncommitted changes. `pytest` fails when the text sent to the model has changed and no result file is for the new text, so after changing a prompt, run its eval again and commit the file. Before committing it, check the "Not scored" lines in the themes file and the "Flagged with no usable reply" lines in the safety file, where refusals and failed calls show up. When Anthropic is busy, the evals send the call again, up to 5 times. The app does not. With a wrong key, or with no model server running, all of them stop with an error and save nothing. Without a key they stop before sending anything.

GitHub can run them too, with the key kept as an Actions secret named `ANTHROPIC_API_KEY` or `KEY`. On the Actions tab pick "eval", then "Run workflow", and choose which evals, the model and the most dollars to spend (2 unless changed). The button is there once `eval.yml` is on the main branch. Before that, a push to a branch named `run-eval` runs all five on `claude-haiku-5-5` with a cap of 2 dollars. The result files and the log go to a new branch, `eval-results-` and the run's number.

`EVAL_MAX_DOLLARS` is the cap. After every call the scripts write its cost, by the prices in `src/depthmap/trace.py`, to `eval/spent.txt`, and they make no more calls once the sum reaches the cap. An eval that is cut short says so and saves no result file. The last call can go over the cap by its own cost, and a call that timed out has no token count, so it is not in the sum. On your own machine the file stays until you delete it, so the cap covers every run since then.
