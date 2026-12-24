# Deploying Depth Map

The API runs on Render's free plan as one web service built from the `Dockerfile` and described in `render.yaml`. Its database is a free Postgres on Neon. Render was picked over Fly.io because the whole setup is that one file in the repo and a few clicks in the dashboard, with no command-line tool to install. Neon was picked over Render's own free Postgres because Render deletes a free database 30 days after it is created.

Know these before you start:

- There is no login. Anyone with the URL can read every entry by guessing a `client_id`, so type only made-up answers into a deployed copy.
- `render.yaml` sets `DEPTHMAP_PROVIDER=fake`, the offline provider. With a real `ANTHROPIC_API_KEY` on a public URL, anyone could spend your key.
- A free web service goes to sleep after 15 minutes without requests. The next request wakes it, which takes about a minute.
- While the service is awake, Render calls `/health` every few seconds. That route does not open the database, so Neon can sleep in the meantime. The cost is that a deploy with a wrong database URL still shows as healthy: `/health/db` opens the database, and the smoke script calls it.
- Neon's free plan gives a project 1 GB of space and 100 CU-hours of compute a month. The database stops when nothing uses it and starts again on the next connection, which adds a moment to that request. Neon does not pause or delete a free project for being inactive.

## Steps

1. Push the branch you want to deploy to GitHub. Render deploys from GitHub, so the commits have to be there.
2. Sign up at https://neon.tech with your GitHub account and create a project in the **AWS US West 2 (Oregon)** region, where `render.yaml` puts the web service. On the project's page choose **Connect** and copy the connection string. It starts with `postgresql://` and holds the database password, so keep it out of the repo.
3. Sign up at https://render.com with your GitHub account and let Render read the `depth-map` repository.
4. In the Render dashboard choose **New**, then **Blueprint**, and pick the `depth-map` repository and the branch from step 1. Render shows `depthmap-api` and asks for `DEPTHMAP_DATABASE_URL`: paste the Neon connection string. Choose **Apply**.
5. Wait for the web service to show **Live**. The first build takes a few minutes. The build log is on the web service's **Events** page if it fails. The tables are made on the first request.
6. Copy the web service's URL from the top of its page. It looks like `https://depthmap-api-xxxx.onrender.com`.
7. Check it from your own machine:

   ```bash
   python scripts/smoke.py https://depthmap-api-xxxx.onrender.com
   ```

   Every line should start with `ok`. The interactive docs are at the same URL with `/docs` on the end.

## The web app on Vercel

The page in `web/` is built once and served as static files. `web/vercel.json` tells Vercel how to build it.

1. Sign up at https://vercel.com with your GitHub account.
2. Choose **Add New**, then **Project**, and import the `depth-map` repository.
3. Set **Root Directory** to `web`. Under **Environment Variables** add `VITE_API_URL` with the Render URL from step 6 above, with no `/` at the end. Choose **Deploy**.
4. Copy the address Vercel gives the site, such as `https://depth-map-xxxx.vercel.app`.
5. Back on Render, open `depthmap-api`, then **Environment**, and add `DEPTHMAP_CORS_ORIGINS` with that Vercel address as its value. Save; Render redeploys by itself. Without this the browser refuses the API's replies.
6. Open the Vercel address, answer a question with something made up, and check that the analysis and the Map appear.

`VITE_API_URL` is read when the page is built, so after changing it, redeploy on Vercel.

## How many people used it

Open the API's address with `/usage` on the end. `sessions` is the number of browsers that sent at least one answer and `answers` is the number of answers. One person on a phone and a laptop is two sessions, your own visits count too, and someone who only looked is not counted. The smoke script's answers are left out.

For counts per day, with feedback, set `DEPTHMAP_ADMIN_TOKEN` on Render under **Environment** to a long random string and keep a copy. `python -c "import secrets; print(secrets.token_urlsafe(32))"` prints one. Then, with the same token in your shell:

```bash
curl -H "Authorization: Bearer $DEPTHMAP_ADMIN_TOKEN" https://depthmap-api-xxxx.onrender.com/admin/stats
```

In PowerShell:

```powershell
Invoke-RestMethod https://depthmap-api-xxxx.onrender.com/admin/stats -Headers @{Authorization = "Bearer $env:DEPTHMAP_ADMIN_TOKEN"} | ConvertTo-Json
```

Days are in UTC. The top-level `sessions` counts each browser once, so it can be lower than the days added up.

What people type in the feedback box is in the `feedback` table. To read it, open the project on Neon, choose **SQL Editor** and run `SELECT created_at, text FROM feedback ORDER BY id;`.

## Limits on answers

`POST /entries` and `POST /ask` together take 30 answers and questions in ten minutes from one address and 100 from everyone together, then replies 429. An answer the phrase lists flag is let through all the same, so its writer still gets the crisis lines.

The address comes from the `CF-Connecting-IP` header, which `render.yaml` names. [Cloudflare](https://developers.cloudflare.com/fundamentals/reference/http-headers/) sets it on the way to Render. Render says it uses Cloudflare but does not document the header, and this has not been checked on the live copy. If the header is missing, everyone counts as one client. If someone finds a way to forge it, the limit of 100 still holds.

## Later

- To use the real model, add `ANTHROPIC_API_KEY` under **Environment** and change `DEPTHMAP_PROVIDER` to `anthropic`. Do this only after the API has a login. `DEPTHMAP_DAILY_MODEL_ANSWERS` then limits a day to 200 answers and questions together. Each makes at most 4 model calls, so the most a day can cost with `claude-haiku-5-5` is about $9 at the [prices](https://platform.claude.com/docs/en/models/haiku-5-5/overview) of December 2026. A failed call is not sent again. Set a spend limit in the Anthropic Console as well. The page then says by itself that answers go to Anthropic; check that the rest of "What is stored" in `web/src/About.tsx` is still true.
- To move to another database, change `DEPTHMAP_DATABASE_URL` under **Environment**. The tables are made on the first request; the old entries stay in the old database.
- Every push to the deployed branch redeploys the web service.
