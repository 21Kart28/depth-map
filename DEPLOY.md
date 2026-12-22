# Deploying Depth Map

The API runs on Render's free plan: one web service built from the `Dockerfile` and one Postgres database, both described in `render.yaml`. Render was picked over Fly.io because the whole setup is that one file in the repo and a few clicks in the dashboard, with no command-line tool to install, and because both the web service and the database have a free plan.

Know these before you start:

- There is no login. Anyone with the URL can read every entry by guessing a `client_id`, so type only made-up answers into a deployed copy.
- `render.yaml` sets `DEPTHMAP_PROVIDER=fake`, the offline provider. With a real `ANTHROPIC_API_KEY` on a public URL, anyone could spend your key.
- A free web service goes to sleep after 15 minutes without requests. The next request wakes it, which takes about a minute.
- A free Postgres database expires 30 days after it is created, has 1 GB of space and no backups. Render emails you before it expires.

## Steps

1. Push the branch you want to deploy to GitHub. Render deploys from GitHub, so the commits have to be there.
2. Sign up at https://render.com with your GitHub account and let Render read the `depth-map` repository.
3. In the Render dashboard choose **New**, then **Blueprint**, and pick the `depth-map` repository and the branch from step 1. Render shows the two things it will create, `depthmap-api` and `depthmap-db`. Choose **Apply**.
4. Wait for the database to show **Available** and the web service to show **Live**. The first build takes a few minutes. The build log is on the web service's **Events** page if it fails.
5. Copy the web service's URL from the top of its page. It looks like `https://depthmap-api-xxxx.onrender.com`.
6. Check it from your own machine:

   ```bash
   python scripts/smoke.py https://depthmap-api-xxxx.onrender.com
   ```

   Every line should start with `ok`. The interactive docs are at the same URL with `/docs` on the end.

## The web app on Vercel

The page in `web/` is built once and served as static files. `web/vercel.json` tells Vercel how to build it.

1. Sign up at https://vercel.com with your GitHub account.
2. Choose **Add New**, then **Project**, and import the `depth-map` repository.
3. Set **Root Directory** to `web`. Under **Environment Variables** add `VITE_API_URL` with the Render URL from step 5 above, with no `/` at the end. Choose **Deploy**.
4. Copy the address Vercel gives the site, such as `https://depth-map-xxxx.vercel.app`.
5. Back on Render, open `depthmap-api`, then **Environment**, and add `DEPTHMAP_CORS_ORIGINS` with that Vercel address as its value. Save; Render redeploys by itself. Without this the browser refuses the API's replies.
6. Open the Vercel address, answer a question with something made up, and check that the analysis and the Map appear.

`VITE_API_URL` is read when the page is built, so after changing it, redeploy on Vercel.

## Later

- To use the real model, add `ANTHROPIC_API_KEY` under **Environment** and change `DEPTHMAP_PROVIDER` to `anthropic`. Do this only after the API has a login.
- When the database expires, delete `depthmap-db` in the dashboard and run **Manual Sync** on the Blueprint to create a new one. The tables are made again on the first request; the old entries are gone.
- Every push to the deployed branch redeploys the web service.
