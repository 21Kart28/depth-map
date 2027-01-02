# Running Depth Map

Needs Python 3.11+. An Anthropic API key is optional.

```bash
python -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
export ANTHROPIC_API_KEY=your-key     # PowerShell: $env:ANTHROPIC_API_KEY = "your-key"
uvicorn depthmap.api:app
```

The commands on this page are for bash. In PowerShell, write `$env:NAME = "value"` for `export NAME=value`, and run the `curl` commands in Git Bash.

To keep entries in PostgreSQL instead, start the database from `docker-compose.yml` and point `DEPTHMAP_DATABASE_URL` at it:

```bash
docker compose up -d db
export DEPTHMAP_DATABASE_URL=postgresql://depthmap:depthmap@localhost:5432/depthmap
```

The tables are made, or brought up to date, when the app starts. A migration that fails stops the start, so a host keeps the version before it. A database that cannot be reached does not: the app starts, and the tables follow on the first request that needs them. Each file in `src/depthmap/migrations/sqlite/` or `src/depthmap/migrations/postgres/` runs once, in name order, and is recorded in a `schema_migrations` table. With `DEPTHMAP_TEST_DATABASE_URL=postgresql://depthmap:depthmap@localhost:5432/depthmap_test` set, `pytest` runs every storage test against Postgres as well; the compose file creates that database and the tests empty it. Without the variable those cases are skipped.

To run the API and Postgres in containers instead, with Docker installed:

```bash
docker compose up --build
python scripts/smoke.py
```

The API is then at `http://localhost:8000`. The smoke script checks it end to end: health, the database, the next question, a guest, one clear and one flagged answer, an account, the entry list, the Map and deleting it all. It takes another base URL as its argument. The container uses the offline provider unless `ANTHROPIC_API_KEY` is set in the shell that runs `docker compose`. `DEPLOY.md` has the steps to put the same image on Render.

The web app is in `web/` (React, TypeScript, Vite). With the API running and Node installed (CI uses Node 24):

```bash
cd web
npm install
npm run dev        # http://localhost:5173
npm test
```

It calls the API at `VITE_API_URL`, `http://localhost:8000` unless `web/.env.local` says otherwise. What someone sees depends on who they are:

| who | where | what |
| --- | --- | --- |
| anyone | `#demo` | a made-up therapist and her three clients, from both sides |
| a therapist | `#clients`, `#invite` | a page for each client: a brief before the session, a map with the client in the middle and the themes around them, the answers the client shares |
| a client | `#today`, `#answers`, `#sharing` | one question at a time, who can read each answer, and the page as the therapist gets it |
| someone with a journal from before | the same and `#map`, `#summary` | the page as it was, with replies from the model |

The demo is on the screen before the API answers: `web/src/demo/snapshot.json` is a copy of what the API sends for a fresh set of made-up people, and the page moves its dates to today. `python scripts/make_demo_snapshot.py` writes it again after a change to the made-up people, the themes or the shape of those replies. A test fails while it is out of date.

A journal is not offered to new people. Build the page with `VITE_SELF_SERVE=1` to offer it: then someone can answer without an account or a therapist. The first answer or an invite code makes a guest, and the browser keeps that guest's secret token in local storage. Opening the page stores nothing. A guest can become an account with a name and a password under Settings. "Your data" there downloads or deletes everything.

An answer can be spoken. The browser turns it into text on the device, and no sound leaves it. The first `npm run dev` or `npm run build` gets the files for that from npm, 26 MB into `web/public/voice`, so it needs a connection. `npm test` works without them.

## The routes

The interactive docs are at `http://127.0.0.1:8000/docs`, with every field and error. Entries are saved in `depthmap.db`, a SQLite file in the folder the API runs from. Routes with a person's data need the token of a guest or an account (see "Guests and accounts").

| route | what it does |
| --- | --- |
| `GET /questions/next` | the next question from `questions.v2.json`: the one answered least, never two about the same subject in a row, with the three kinds (what happened, what is hard to say, what went well) spread out. A client starts with two easy ones. `?skip=` with a question's id leaves that one out and can be repeated, up to 50 times |
| `POST /entries` | takes `question_id` and `response`, returns the entry with its analysis, or the fixed reply when the answer is flagged |
| `POST /entries` with `follow_up_to` | the same for the question at the end of a reply: the entry's id instead of `question_id` |
| `GET /entries` | the person's entries, newest first. A flagged one has no `analysis`, and what the risk check found is in no reply |
| `DELETE /entries/{id}` | delete one entry, with the answers to its follow-up questions |
| `GET /map`, `POST /map/actions` | the themes with their answers; what the person did to a theme (`mark`, `link`, `unlink`, `rename`, `retire`, `add`), up to 1,000 changes |
| `POST /ask` | answers a question from the person's own entries |
| `POST /feedback` | a note about the app itself |
| `GET /admin/stats` | how many guests and accounts have answered, counts per day, and how the model calls went, for whoever sends the token in `DEPTHMAP_ADMIN_TOKEN` |
| `GET /health`, `GET /health/db` | the provider and the commit that is running; the second one opens the database |

What happens to an answer, in order (`Pipeline._answer` in `src/depthmap/pipeline.py`):

1. **Risk check.** The phrase lists in `lexicon.json`, then a separate model call when a real model is on. An answer to a follow-up question that the lists flag is flagged too, whatever it says. A flagged answer is stored with what the check found and never analyzed. Its reply is the fixed text in `safe_response.json`.
2. **Earlier answers.** For a follow-up, the answer it is about. With the local embedder on, up to `DEPTHMAP_RETRIEVAL_K` (3) related ones too.
3. **One model call** for the themes, the reflection and the question back. Someone with a therapist gets the themes and the quotes only: what the model wrote back is not stored and not sent.
4. **Wording rules** from `banned_terms.json`: advice, diagnosis words, reassurance, praise, dates that are not in the answer. When a reply breaks one, the model is asked once more, and a second failure is a 502. A quote that is not in the answer is left out.

A follow-up is refused with a 409 when its entry has no question of its own (a flagged entry, or one from the keyword program) or when it would be the third in a row, and with a 404 when the entry is not the person's own. The same answer sent twice in a row to the same question within an hour is stored once, and the second reply is the same entry. A flagged one gets the fixed reply again, without a second check. On the Map an answer and its follow-ups count as one.

## Settings

`.env.example` lists every setting with its default. Set them as environment variables or in a `.env` file in the folder the API runs from. Without a key, or with `DEPTHMAP_PROVIDER=fake`, everything runs offline on the keyword program. With a key and `DEPTHMAP_PROVIDER` left out or on `auto`, the Anthropic model answers.

## Questions about earlier answers

```bash
curl -X POST localhost:8000/ask -H "Authorization: Bearer the-token" -H "Content-Type: application/json" -d '{"question": "What came of the call with my landlord?"}'
```

The reply is a short `answer` and the `entries` it rests on, or an empty list when none settles the question. The app shows the model every entry of that person, up to 40 entries and 20,000 characters, and the model has to name the ones it used. Someone with more than that gets only the 5 entries closest to the question. An answer that needs more than those 5, such as a count, then comes out incomplete, and the reply does not say so. A reply that names an entry it was not shown, or breaks the wording rules, is asked for once more, and a second failure is a 502. The question goes through the same risk check as an answer. When it is flagged, it is stored and the fixed reply comes back.

Past those limits it works much better with lookup by meaning (below) than by shared words, because a question rarely uses the words of the answer. The keyword program only lists entries that share a word with the question. The web page has no box for this yet.

## Lookup by meaning

```bash
pip install -e ".[local]"
python scripts/get_model.py           # 23.5 MB, into models/
```

Then set `DEPTHMAP_EMBEDDING_PROVIDER=local`. The model is all-MiniLM-L6-v2 (Apache-2.0) in a smaller form with 8-bit numbers. It turns each answer into a vector, a list of 384 numbers, and answers about similar things get vectors that point the same way. It sends nothing anywhere. It reads the first 256 word pieces of an answer, about 200 words.

Each stored vector keeps the name of the model that made it, and only vectors from the current model are compared. Answers stored before the switch have no such vector and are not found.

## An open model on this machine

`DEPTHMAP_PROVIDER=local` sends every prompt to a model server on your own machine, so no key is needed, nothing is paid for and no answer leaves it. The open model in [EVALS.md](EVALS.md) is Qwen3.5-4B (Apache-2.0) on [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13368), with the 2.9 GB file `Qwen3.5-4B-Q4_K_M.gguf` from [Hugging Face](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF). It took 4 GB of memory on the graphics card.

```bash
llama-server -m Qwen3.5-4B-Q4_K_M.gguf --alias qwen3.5-4b --port 8080 --ctx-size 24576 --parallel 2 --reasoning off
export DEPTHMAP_PROVIDER=local
uvicorn depthmap.api:app
```

`DEPTHMAP_LOCAL_URL` and `DEPTHMAP_MODEL` point the app at another address or model. The server has to accept a JSON schema in `response_format` on `/v1/chat/completions`. The risk check's second half is on with this provider, as with Anthropic.

## Guests and accounts

Every answer belongs to a person, and the server decides who is asking from a token in the `Authorization` header.

```bash
curl -X POST localhost:8000/guests -H "Content-Type: application/json" -d '{}'
curl localhost:8000/entries -H "Authorization: Bearer the-token-from-the-reply"
```

| route | what it does |
| --- | --- |
| `POST /guests` | a new guest and their token, which never expires |
| `POST /accounts` | a new account from `username`, `password` and maybe `invite_code` and `name`; with a guest's token the guest becomes the account and keeps the answers |
| `POST /me/invite` | `invite_code`, for a guest or an account that has none yet; the answers stay |
| `POST /sessions` | sign in with `username` and `password`, for a token that lasts 30 days |
| `POST /sessions/google` | the same with the `code` that Google sent back and the page's `verifier`; a guest who is new here becomes the account |
| `GET`, `POST`, `DELETE /me/google` | what opens this account; add Google, with the password; take it off again, unless it is the only way in |
| `POST /me/guest` | move what a guest wrote into this account, with the guest's token as `guest_token`; the guest is gone afterwards. Not into a therapist's account, which holds no answers |
| `DELETE /sessions` | end this token |
| `GET /me`, `GET /me/export` | who the token belongs to, as `has_therapist` whether they answer for a therapist now, and as `was_client` whether they ever did; everything they wrote and did, with each analysis, but not what the risk check found |
| `PUT /me/name` | `name`, what other people see instead of the username, up to 60 characters |
| `DELETE /me/answers`, `DELETE /me` | delete all answers, feedback and theme actions; the same and the person too |

After a sign-in to an older account with a guest's token, `guest_answers` says how many answers stayed with the guest. The page asks whether to move or delete them. The routes with `google` in them exist only with the three `DEPTHMAP_GOOGLE_` settings, and work only for the page at the first address in `DEPTHMAP_CORS_ORIGINS`. An account made with Google has a made-up name, no password, and a row in `google_accounts` with an HMAC of Google's number for the person.

A username is 3 to 30 letters, digits, `_` or `-`, and capitals make no difference. A password has 15 to 200 characters, because [OWASP](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html) calls anything shorter weak without a second factor. It is stored as a scrypt hash with one of the [settings OWASP lists](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). There is no email address, so a forgotten password cannot be reset. Of a token only the SHA-256 is stored.

With `DEPTHMAP_INVITE_CODE` set, only guests and accounts that have given that code get the provider in the settings; everyone else gets the keyword program. `GET /health` names the provider that someone without an account gets, and as `risk_check` the one that reads their answers for danger.

### Therapists and clients

`POST /demo` makes a made-up therapist and three made-up clients for one visitor and returns a token for each. Their answers were written by hand. The visitor can add 5 answers and 5 lines for the session, and those are read like anyone else's. Anyone can ask for a set, so together they get at most half of the day's model answers and half of the budget. The tokens work for 24 hours, and the next `POST /demo` deletes what is older.

With `DEPTHMAP_SHARING=true` real accounts can do the same: `POST /accounts` with `"therapist": true` makes a therapist's account. It is off by default, because no clinician has reviewed it. While it is off, a therapist's account can be made and cannot invite anyone.

| route | what it does |
| --- | --- |
| `POST /therapist/invitations` | `emergency`, what the client should do in an emergency between sessions, and `told: true`, that the client knows it is optional. The code is shown once, works once and for 7 days. At most 20 are open |
| `GET /therapist/invitations`, `DELETE /therapist/invitations/{id}` | the ones nobody has accepted; take one back |
| `GET /invitations/{code}` | who asks and what to do in an emergency. It needs no token, so someone can read it before they have an account |
| `POST /me/therapist` | `code`, which accepts the invitation, and `consent_version`, the date of the text the page showed before. Nothing is shared by that |
| `GET /me/sharing` | the themes the person could share, their shares, what a therapist ended in the last 30 days, and the newest 100 lines of the log of who opened their page |
| `PUT /me/shares/{id}` | `themes`. That alone shows no answer |
| `PUT /me/shares/{id}/answers` | `entry_id` and `released`: let the therapist see one answer, or take that back |
| `PUT /entries/{id}/themes` | `themes`, up to 4 that its writer gives the answer, or `null` for the ones that were found. The analysis stays as it was, and what the model worded about the answer no longer goes to the therapist. Where this would show the therapist an answer they did not see, its sharing is taken back |
| `PUT /me/shares/{id}/agenda` | `text`, a line about what to talk about, or `null` to take it back. It goes through the risk check first. `reason` says what came of it: `sent`, `cleared`, `flagged` or `not_checked` |
| `GET /me/shares/{id}/preview` | the page the therapist of that share gets, word for word. Not in the log |
| `DELETE /me/shares/{id}` | stop sharing. For 30 days the therapist's list says so, with the day |
| `GET /therapist/clients` | the clients with their session dates, how many answers are new, and a `version` that changes when the page does |
| `GET /therapist/clients/{id}` | a client's page: the brief, the map, the answers. Each call is a line in the client's log. With `?is_open=true` it is the same opening as the one before, for a page that reads what changed |
| `PUT /therapist/clients/{id}` | the dates of the last and the next session, and what was agreed. The client can read all three |
| `DELETE /therapist/clients/{id}` | end it from the therapist's side. For 30 days the client's pages say so |

An answer reaches the therapist only when the client shares it and every theme on it. A follow-up needs the answer before it to be seen too. A flagged answer and one without a theme never do; the client can give that one a theme. A flagged line for the session goes nowhere either, and takes an earlier line back with it. It is kept with the client's own answers, because the fixed reply says it is saved, and the client's page says that it was not sent until they send another one or the session has passed.

An open page asks every 10 seconds whether its `version` is still the one of the list, and reads itself again when it is not. The version is made from what the page shows, so it says nothing about what the client keeps.

The text someone agrees to is in `web/src/client/InvitationText.tsx` and `Consent.tsx`. A change of it needs a new `CONSENT_VERSION`, and a test fails until it has one. The version and the time are stored with the share.

`src/depthmap/sharing.py` has the rule, `src/depthmap/brief.py` what the brief counts, and `tests/test_sharing.py`, `tests/test_client_answers.py`, `tests/test_client_sorting.py` and `tests/test_ended_shares.py` try to get around it.

What the brief calls new is what came after the day of the last session that the therapist entered. It counts and quotes, and no model writes any of it.

`DEPTHMAP_CHECK_EVERYONE=true` adds the second half of the risk check for people who have not given the invite code: the provider in the settings reads each answer the phrase lists let through, and the keyword program still writes the reply. When the model does not answer, the answer is refused with a 502 and not stored, as for everyone else. With Anthropic it needs a budget, and it stops once the month's spending reaches half of it; after that the phrase lists check alone, and `/health` still names Anthropic. What a guest wrote is never shown to the model later, even when they give the invite code afterwards.

Every error from `POST /entries` and `POST /ask` also has `emergency`, `resources_intro` and `resources`, the crisis lines from the fixed reply, for the page to show. The whole fixed reply cannot go with an error, since it says "Your entry is saved".

An answer that is still with the model when its writer deletes all answers is refused and not stored, with a 409. So is a follow-up when only the entry it is about is deleted, with a 404. A flagged one is stored and gets the fixed reply.

## What each model call took

Every call to a model leaves one row in the `model_calls` table: which step it was for, the model, the seconds, the tokens in and out, and whether it replied, refused or failed. The row has the id of the person, so it goes when they delete their answers, and no text from the answer. The same line goes to the log, without the id. `GET /admin/stats` adds the newest 2,000 up per step: how many calls and failures, how many answers needed a second call, the median and 95th percentile of the seconds, the tokens, and the dollars when the model's price is in `src/depthmap/trace.py`.

## Limits

`POST /entries` and `POST /ask` share five limits. Going over one is a 429, and nothing is stored, except for an answer the phrase lists flag (below).

- 30 answers or questions in ten minutes from one client address (`DEPTHMAP_RATE_LIMIT_CLIENT`). It goes by address, because anyone can become a new guest at any time.
- 100 in ten minutes from everyone (`DEPTHMAP_RATE_LIMIT_TOTAL`). It holds even when someone keeps changing address. The cost is that one person with many addresses can use it up for everyone.
- 200 a day that reach the model (`DEPTHMAP_DAILY_MODEL_ANSWERS`), counted in the database so a restart does not reset it. It is off when everything runs offline, and the checks that `DEPTHMAP_CHECK_EVERYONE` adds do not count. A day starts at 00:00 UTC.
- 50 of those 200 from one client address (`DEPTHMAP_RATE_LIMIT_CLIENT_DAY`), so that one visitor cannot use up the day for everyone. A place is free again 24 hours after it was taken. It is off while requests come without the header that `DEPTHMAP_CLIENT_IP_HEADER` names, because then everyone would look like one visitor.
- A budget for the month in dollars (`DEPTHMAP_MONTHLY_BUDGET`), off unless it is set. It adds up the tokens of each call at the prices in `src/depthmap/trace.py`. `DEPLOY.md` says how far answers in flight can go over it.

Changes to the Map and feedback share a limit ten times that size, counted apart from the answers. Signing in, making an account and giving an invite code share their own: 30 tries in ten minutes from one address and 100 from everyone. Ten wrong passwords for one username close it for ten minutes, for the address they came from only. At most 4 passwords are hashed at once and the next one gets a 503, because each takes 16 MB.

At most 20 answers wait for the model at the same time; the next one gets a 503. That keeps threads free, so a flagged answer never waits behind the model. An answer sent again while the first copy is still being read gets a 503 too.

The first two limits and the 50 for one address are counted in memory, so a restart clears them. A failed analysis counts as one, and the same answer sent again within the hour does not. The phrase lists run before all five. Over the first two, a flagged answer is refused like any other and not stored, and the error carries the crisis lines. Over the others it is stored and gets the fixed reply, because it needs no model. When the day's model answers are used up, an answer the lists let through is refused and not analyzed, because the model half of the risk check could not look at it.

## The evals

These run offline, need no key and print a table:

```bash
python eval/run_themes.py
python eval/run_map.py                    # the Maps of 10 made-up people, against those from the labels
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

Five scripts can score a real model. With a key, each run spends money and sends the made-up cases to Anthropic. Commit your code first, so the commit in the result file is the code that ran, and set `ANTHROPIC_API_KEY` as above. With `DEPTHMAP_PROVIDER=local` they score the model on your machine instead, for free.

```bash
python eval/run_themes.py --real           # up to 50 model calls
python eval/run_map.py --real              # about 175 model calls
python eval/run_safety.py --classifier     # about 350 model calls
python eval/run_replies.py                 # about 45 model calls: replies to 42 answers that are not for choosing a prompt
```

The themes run makes one risk check call and one analysis call for each of the 25 answers. With `--no-examples` it takes the example answers out of the prompt first, to show how much the score leans on them; the app's prompt stays as it is. It also saves a sheet, `replies-*.csv`, with what the model wrote back to each answer. Two people rate a copy each with 0 or 1, without seeing the other's, and `python eval/rate_replies.py mine.csv theirs.csv` counts how often each rule held and how far the two agree. The safety run calls the model only on the answers the phrase lists let through. A reply that fails its checks is asked for once more, so the most either can make is double. `DEPTHMAP_MODEL` picks the model.

`eval/run_ask.py` scores four ways to answer questions about earlier entries, on 84 made-up questions in `eval/questions.json`. One of the four is an agent, `eval/ask_steps.py`, which is not in the app. It needs the lookup model as well:

```bash
python scripts/get_model.py
python eval/run_ask.py                     # about 200 model calls with Haiku; --held-out for the people kept aside, about 270
python eval/run_ask.py --held-out --only everything    # only the way the app does it, about 50
```

Each writes a file such as `eval/results/themes-claude-haiku-5-5-2026-12-25-2106.md` with the date, commit, model, prompt versions and table. `-dirty` after the commit means there were uncommitted changes. `pytest` fails when a prompt has changed and no result file is for the new text, so run its eval again and commit the file. It does not check the whole-Map file, so run that one again too. Before committing it, check the "Not scored" lines in the themes file and the "Flagged with no usable reply" lines in the safety file, where refusals and failed calls show up. When Anthropic is busy, the app sends a call once more, a second later, and the evals keep trying for longer. A call that timed out is sent again only by the evals. With a wrong key, or with no model server running, all of them stop with an error and save nothing. Without a key they stop before sending anything.

GitHub can run them too, with the key kept as an Actions secret named `ANTHROPIC_API_KEY` or `KEY`. On the Actions tab pick "eval", then "Run workflow", and choose which evals, the model and the most dollars to spend (2 unless changed). A push to a branch named `run-eval` runs all six on `claude-haiku-5-5` with a cap of 2 dollars. The result files are attached to the run as `eval-results-` and its number. Download and commit them.

A new wording of the danger check can be scored before the app has it. Put it in the `risk_prompt` box of that form, or in `EVAL_RISK_PROMPT` on your own machine. Tick `practice` (`--practice`) while you compare wordings: it leaves out `tests/safety/risk_answers.json`, which is for scoring the chosen one once. After that the 130 answers are used up, so the next change needs new ones.

The prompt for themes and replies works the same way, with the `analysis_prompt` box or `EVAL_ANALYSIS_PROMPT`. Give it the text of `SYSTEM_PROMPT` in `src/depthmap/prompts/analysis.py` with your changes. The list of themes is added after it. The runs of themes, replies and whole Maps use it, and the result files name it one version higher than the app's. The box keeps no line breaks, so send a longer text from a file: `gh workflow run eval.yml -F analysis_prompt=@new.txt`, with `-f safety=false -f attack=false -f ask=false` to leave out the rest. To compare, run the replies once more without it.

`EVAL_MAX_DOLLARS` is the cap. After every call the scripts write its cost, by the prices in `src/depthmap/trace.py`, to `eval/spent.txt`, and they make no more calls once the sum reaches the cap. An eval that is cut short says so and saves no result file. The last call can go over the cap by its own cost, and a call that timed out has no token count, so it is not in the sum. On your own machine the file stays until you delete it, so the cap covers every run since then.
