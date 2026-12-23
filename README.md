# Depth Map

A reflective-questioning tool in two parts. Depth asks specific, open questions and analyzes each answer: it picks themes from a fixed list in `src/depthmap/data/codebook.json`, reads the tone, and writes a short reflection and one follow-up question. Map lists the themes that recur across answers and links each one back to the entries it came from.

## Run it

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

The API is then at `http://localhost:8000`. The smoke script checks it end to end: health, the next question, one clear and one flagged answer, the entry list and the Map. It uses only the standard library and takes another base URL as its argument. The container reads every setting from environment variables; `.env.example` lists them all. It uses the offline provider unless `ANTHROPIC_API_KEY` is set in the shell that runs `docker compose`. `DEPLOY.md` has the steps to put the same image on Render.

The web app in `web/` (React, TypeScript, Vite) shows one question, sends the answer, and shows the analysis or the fixed reply, then the Map. With the API running and Node installed (CI uses Node 24):

```bash
cd web
npm install
npm run dev        # http://localhost:5173
npm test
```

It calls the API at `VITE_API_URL`, `http://localhost:8000` unless `web/.env.local` says otherwise. Each browser keeps a random `client_id` in local storage, so it sees only its own entries.

It asks one question at a time until you type `q`, each one after a framing sentence. Entries are saved in `depthmap.db`, a SQLite file in the folder you run it from (`DEPTHMAP_DB_PATH` moves it), so they are still there the next time you start it. The next question is the one you've answered least among those the rules allow: never two `disclosure` questions in a row, never two from the same domain in a row, and none marked `clinician_gated`. Ties go to whichever comes first in `src/depthmap/data/questions.v2.json`. Pass `--question-id well-01` (or any other id in that file) to start with a different question.

The key can also go in a `.env` file in the folder you run it from. Without a key, or with `DEPTHMAP_PROVIDER=fake`, it runs offline on a fake provider that builds its reply from your answer; the first line it prints says which provider is active. `DEPTHMAP_MODEL` picks the model. `DEPTHMAP_QUESTION_BANK=v1` switches back to the first bank in `questions.json`, which has no framing sentences and only the least-answered rule.

The same loop is available over HTTP:

```bash
uvicorn depthmap.api:app
```

`GET /questions/next` returns the next question (add `?client_id=...` to pick for another client). `POST /entries` takes `{"question_id": "...", "response": "..."}` and returns the stored entry with its analysis. Two more fields are optional: `client_id`, and `client_emotion`, the person's own word for how they felt, which is stored as given and never written by the model. `GET /entries` lists one client's entries newest first (the same `?client_id=...`). `GET /usage` returns two numbers, how many clients have answered and how many answers there are, without the smoke script's. `POST /feedback` stores a note about the app itself. `GET /admin/stats` gives sessions, answers and feedback per day to whoever sends the token in `DEPTHMAP_ADMIN_TOKEN`. Every answer goes through a risk check before anything else: the phrase lists in `src/depthmap/data/lexicon.json`, then a separate model call that is on with the Anthropic provider and off with the fake one (`DEPTHMAP_RISK_CLASSIFIER` overrides that). A flagged answer is never analyzed. It is stored with what the check found, and the reply is the fixed text in `safe_response.json` with the crisis lines in `crisis_resources.json`; `DEPTHMAP_REVIEW_LATENCY` and `DEPTHMAP_EMERGENCY_INSTRUCTIONS` fill in the two parts a clinician sets. Before an analysis is stored, its wording is checked against the patterns in `src/depthmap/data/banned_terms.json` (advice, diagnosis words, reassurance, praise, dates that are not in the answer); if a reply fails, the model is asked once more, and a second failure returns a 502. Each stored answer also gets a vector, a list of numbers used to compare answers, made offline from its words unless `DEPTHMAP_EMBEDDING_PROVIDER` names a hosted service. Before a new answer is analyzed, the model is shown up to `DEPTHMAP_RETRIEVAL_K` (3) of the same client's earlier answers, with their dates, picked by cosine similarity of the vectors and only when it is at least `DEPTHMAP_RETRIEVAL_THRESHOLD` (0.3). `GET /map` (or `python -m depthmap --map`) lists the themes that came up in at least 3 of a client's entries spanning at least 14 days, each with its entries and the first part of each answer. `POST /map/actions` records what a clinician did to a theme (`acknowledge`, `merge`, `rename`, `retire` or `add`), and the Map replays those actions in order. A browser may call the API only from the addresses in `DEPTHMAP_CORS_ORIGINS`, comma separated, which is `http://localhost:5173` (the web app's dev server) by default. The interactive docs are at `http://127.0.0.1:8000/docs`. The server reads and writes the same `depthmap.db`.

`python eval/run_themes.py` sends the 25 answers in `eval/themes.json` through `POST /entries` and compares the themes it picks with hand labels, code by code and over all codes. The answers are synthetic, and the labels are placeholders written by the author; no clinician has checked them. With the offline keyword provider, 5 of its 32 picks match a label and it finds 5 of the 37 labeled themes: precision 0.16 and recall 0.14. That provider picks a code only when a word from the code's id is in the answer, and picks one anyway when none is, so these numbers say nothing about the real model. `--real` runs the same set through the provider in the settings; that has not been done.
