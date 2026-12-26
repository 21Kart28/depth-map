# Deploying Depth Map

The API runs on Render's free plan as one web service built from the `Dockerfile` and described in `render.yaml`. Its database is a free Postgres on Neon. Render was picked over Fly.io because the whole setup is that one file in the repo and a few clicks in the dashboard, with no command-line tool to install. Neon was picked over Render's own free Postgres because Render deletes a free database 30 days after it is created.

Know these before you start:

- Everyone who answers gets a secret token, and the API shows a person's answers only to that token. You can still read every answer in the database, and the text is stored as it was written.
- `render.yaml` sets `DEPTHMAP_PROVIDER=fake`, the offline keyword program. "Turn on the real model" below has the steps to change that for people you invite, without strangers being able to spend your key.
- A free web service goes to sleep after 15 minutes without requests. The next request wakes it, which takes about a minute.
- While the service is awake, Render calls `/health` every few seconds. That route does not open the database, so Neon can sleep in the meantime. The cost is that a deploy with a wrong database URL still shows as healthy: `/health/db` opens the database, and the smoke script calls it.
- Neon's free plan gives a project 1 GB of space and 100 CU-hours of compute a month. The database stops when nothing uses it and starts again on the next connection, which adds a moment to that request. Neon does not pause or delete a free project for being inactive.

## Steps

1. Push the branch you want to deploy to GitHub. Render deploys from GitHub, so the commits have to be there.
2. Sign up at https://neon.tech with your GitHub account and create a project in the **AWS US West 2 (Oregon)** region, where `render.yaml` puts the web service. On the project's page choose **Connect** and copy the connection string. It starts with `postgresql://` and holds the database password, so keep it out of the repo.
3. Sign up at https://render.com with your GitHub account and let Render read the `depth-map` repository.
4. In the Render dashboard choose **New**, then **Blueprint**, and pick the `depth-map` repository and the branch from step 1. Render shows `depthmap-api` and asks for `DEPTHMAP_DATABASE_URL`: paste the Neon connection string. Choose **Apply**.
5. Wait for the web service to show **Live**. The first build takes a few minutes. The build log is on the web service's **Events** page if it fails. The tables are made when the app starts, and a migration that fails stops the deploy, so the version before it stays up.
6. Copy the web service's URL from the top of its page. It looks like `https://depthmap-api-xxxx.onrender.com`.
7. Check it from your own machine:

   ```bash
   python scripts/smoke.py https://depthmap-api-xxxx.onrender.com
   ```

   Every line should start with `ok`. The script makes one account and deletes it again, also when a check fails. The interactive docs are at the same URL with `/docs` on the end.

## The web app on Vercel

The page in `web/` is built once and served as static files. `web/vercel.json` tells Vercel how to build it.

1. Sign up at https://vercel.com with your GitHub account.
2. Choose **Add New**, then **Project**, and import the `depth-map` repository.
3. Set **Root Directory** to `web`. Under **Environment Variables** add `VITE_API_URL` with the Render URL from step 6 above, with no `/` at the end. Choose **Deploy**.
4. Copy the address Vercel gives the site, such as `https://depth-map-xxxx.vercel.app`.
5. Back on Render, open `depthmap-api`, then **Environment**, and add `DEPTHMAP_CORS_ORIGINS` with that Vercel address as its value. Save; Render redeploys by itself. Without this the browser refuses the API's replies.
6. Open the Vercel address, answer a question with something made up, and check that the analysis and the Map appear.

`VITE_API_URL` is read when the page is built, so after changing it, redeploy on Vercel.

## What a push to main does

Render and Vercel both start on their own. Render needs minutes and Vercel seconds, and a new page on the old API stored answers under the wrong person when it was tried. So `web/scripts/wait-for-api.mjs` holds a production build until the API's `/health` names the same commit, for at most 20 minutes. If that never happens the build fails and the old page stays up. It needs the commit from Vercel, which gives it to a build as long as **Automatically expose System Environment Variables** is ticked under the project's environment variables.

The `live` workflow on GitHub waits for the same commit, runs the smoke script against the live API and checks that the page was built from it. It can also be started by hand on the Actions tab. Vercel builds a preview of every branch except `run-eval` and `eval-*` (`web/vercel.json`).

## Turn on the real model

People you give the invite code to get the Anthropic model. They do not need an account for it. Everyone else stays on the keyword program. If you choose so in step 4, the model also checks their answers for danger, and only that.

1. Set a limit at Anthropic first. This one is outside the app's code, so it holds even when the code has a bug: open [Spend limits](https://platform.claude.com/spending/spend-limits) in the Claude Console and set a **Monthly spend limit**, for example $5. [Anthropic's page on limits](https://platform.claude.com/docs/en/api/rate-limits) shows the steps.
2. Make an API key in the Console. On Render open `depthmap-api`, then **Environment**, and add it as `ANTHROPIC_API_KEY`.
3. On the same page, look at `DEPTHMAP_INVITE_CODE`. Render made it up from `render.yaml`. If it is missing or empty, stop and add one, because without a code everyone gets the real model. `python -c "import secrets; print(secrets.token_urlsafe(16))"` prints one.
4. In `render.yaml` change the value of `DEPTHMAP_PROVIDER` to `anthropic` and, if you want another budget than $5, the value of `DEPTHMAP_MONTHLY_BUDGET`. If people you do not know can open the site, also change `DEPTHMAP_CHECK_EVERYONE` to `"true"`: the phrase lists alone missed 20 of 60 sentences that say danger plainly. The page then tells guests that Anthropic reads their answers for this. Commit and push. Do this in the file: [the next sync overwrites](https://render.com/docs/infrastructure-as-code) a change made only in the dashboard.
5. When Render shows **Live**, run `python scripts/smoke.py` with your URL. The last line has to say `fake provider`, which is what a visitor without the code gets, and `risk check: anthropic` if you turned that on. If it says `anthropic provider`, set `DEPTHMAP_PROVIDER` back to `fake` and `DEPTHMAP_CHECK_EVERYONE` to `"false"`, and check step 3.
6. On the page, open **I have an invite code** under Account, enter it and answer a question. The page then says that answers go to Anthropic. Check that "What is stored" is still true.
7. Send the code to the people you invite. Send it as text, never in a link.

A new code locks nobody out: people who gave the old one keep the real model. To change one account, run this in Neon's **SQL Editor** with `true` or `false`. For all guests at once, end it with `WHERE username IS NULL`. Before you take the model away from someone, set a new code, or they can type in the old one again:

```sql
UPDATE people SET invited = false WHERE username = 'their-name';
```

### What it can cost

- An answer costs about a tenth of a cent with `claude-haiku-5-5`. In the evals it read 5,600 tokens and wrote 890 per answer, risk check included, which is $0.0010 at the [prices](https://platform.claude.com/docs/en/models/haiku-5-5/overview) of December 2026. A budget of $5 is then about 5,000 answers a month. Those answers were one paragraph with no earlier entries in the prompt; longer ones cost more.
- `DEPTHMAP_MONTHLY_BUDGET` adds up what each call cost, from its tokens and the prices in `src/depthmap/trace.py`. When the month's sum reaches the budget, new answers for the real model get a 429 until the 1st at 00:00 UTC. A flagged answer still gets the crisis lines.
- The check comes before an answer and the cost is known after it, so answers already with the model can go past the budget. At most 20 are at once. With `claude-haiku-5-5` the longest possible answer costs at most $0.06 and the longest possible question to `POST /ask` at most $0.23, so the most it can go over is about $4.60. That takes 20 people sending 5,000 emoji each at the same second to `POST /ask`, which the page does not use. With 20 of the longest answers it is about $1.20. A dearer model raises both by as much as its price is higher.
- A call that times out returns no token count, so it is recorded as $0. Anthropic may still charge for it. This is one more reason for the limit in step 1.
- The app refuses to start with a budget and a model that has no price in `trace.py`, because it could not count what it costs.
- Checking a guest's answer for danger took Haiku about 780 tokens read and 60 written in the evals, so 1,000 of them cost about $0.11. These checks stop once the month's spending, by guests and invited people together, reaches half of the budget, so a flood of guests leaves the other half to invited people. After that the phrase lists check guests alone, and the log says so. They do not count towards the daily limit.
- `DEPTHMAP_DAILY_MODEL_ANSWERS` limits a day to 200 answers and questions together. A failed call is not sent again.

## Answers nobody can reach

Before there were accounts, each browser made up its own id. Those answers are still in the database, but no token opens them, so nobody sees them on the page or can delete them there. To remove them, and any notes sent without a token, run this in Neon's **SQL Editor**:

```sql
BEGIN;
DELETE FROM model_calls WHERE client_id IS NULL;
DELETE FROM analyses WHERE entry_id IN
    (SELECT id FROM entries WHERE client_id NOT IN (SELECT id FROM people));
DELETE FROM entries WHERE client_id NOT IN (SELECT id FROM people);
DELETE FROM theme_actions WHERE client_id NOT IN (SELECT id FROM people);
DELETE FROM feedback WHERE client_id NOT IN (SELECT id FROM people);
COMMIT;
```

Read the feedback first if you want to keep it, or leave its line out.

## What a delete leaves behind

`DELETE /me` removes the person and everything of theirs from every table in one transaction. The month's sum of dollars stays, because the money is spent; it says nothing about who. And Neon keeps a history of changes so a database can be put back to an earlier moment: [6 hours](https://neon.com/docs/postgres/backup-restore/history-window) on the free plan, then it is removed. You can lower that to zero under **Settings**, then **Postgres**, then **History window**, and lose the ability to undo your own mistakes. A branch or snapshot you make yourself keeps its copy until you delete it. The log on Render has the ids of entries, and no text, name or token.

## How many people used it

Open the API's address with `/usage` on the end. `sessions` is the number of guests and accounts with at least one answer and `answers` is the number of answers. One person who is a guest on a phone and on a laptop is two sessions, your own visits count too, and someone who only looked is not counted. The smoke script's answers are left out, and so are deleted ones.

For counts per day, with feedback, set `DEPTHMAP_ADMIN_TOKEN` on Render under **Environment** to a long random string and keep a copy. `python -c "import secrets; print(secrets.token_urlsafe(32))"` prints one. Then, with the same token in your shell:

```bash
curl -H "Authorization: Bearer $DEPTHMAP_ADMIN_TOKEN" https://depthmap-api-xxxx.onrender.com/admin/stats
```

In PowerShell:

```powershell
Invoke-RestMethod https://depthmap-api-xxxx.onrender.com/admin/stats -Headers @{Authorization = "Bearer $env:DEPTHMAP_ADMIN_TOKEN"} | ConvertTo-Json
```

Days are in UTC. The top-level `sessions` counts each guest or account once, so it can be lower than the days added up.

What people type in the feedback box is in the `feedback` table. To read it, open the project on Neon, choose **SQL Editor** and run `SELECT created_at, text FROM feedback ORDER BY id;`.

## Limits on answers

`POST /entries` and `POST /ask` together take 30 answers and questions in ten minutes from one address and 100 from everyone together, then replies 429. The 429 for an answer the phrase lists flag carries the crisis lines, and the page shows them. Changes to the Map and feedback have a limit of their own, ten times as high.

The address comes from the `CF-Connecting-IP` header, which `render.yaml` names. [Cloudflare](https://developers.cloudflare.com/fundamentals/reference/http-headers/) sets it on the way to Render. Render says it uses Cloudflare but does not document the header, and this has not been checked on the live copy. If the header is missing, everyone counts as one client. If someone finds a way to forge it, the limit of 100 still holds.

Signing in and making an account share a limit of their own: 10 tries in ten minutes from one address, 10 for one username and 100 from everyone. `POST /guests` has none, because a limit there would stand between someone in danger and the crisis lines.

## Later

- To move to another database, change `DEPTHMAP_DATABASE_URL` under **Environment**. The tables are made when the app starts; the old entries stay in the old database.
- Every push to the deployed branch redeploys the web service. The image installs the versions in `constraints.txt`, so a push does not bring in a new release of a library on its own.
