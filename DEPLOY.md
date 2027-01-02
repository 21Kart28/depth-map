# Deploying Depth Map

The API runs on Render's free plan as one web service built from the `Dockerfile` and described in `render.yaml`. Its database is a free Postgres on Neon. Render was picked over Fly.io because the whole setup is that one file in the repo and a few clicks in the dashboard, with no command-line tool to install. Neon was picked over Render's own free Postgres because Render deletes a free database 30 days after it is created.

Know these before you start:

- Everyone who answers gets a secret token, and the API shows a person's answers only to that token. You can still read every answer in the database, and the text is stored as it was written.
- `render.yaml` sets `DEPTHMAP_PROVIDER=auto`. Without a key the offline keyword program answers. With one, every visitor gets the Anthropic model, up to $5 a month for all of them together. "Turn on the real model" below has the steps.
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
6. Open the Vercel address and choose **Open the demo**. Switch to Maya, save an answer with something made up, choose **Let Dr. Ortiz see it**, switch back, and check that it is on her page.

`VITE_API_URL` is read when the page is built, so after changing it, redeploy on Vercel.

## What a push to main does

Render and Vercel both start on their own. Render needs minutes and Vercel seconds, and a new page on the old API stored answers under the wrong person when it was tried. So `web/scripts/wait-for-api.mjs` holds a production build until the API's `/health` names the same commit, for at most 20 minutes. If that never happens the build fails and the old page stays up. It needs the commit from Vercel, which gives it to a build as long as **Automatically expose System Environment Variables** is ticked under the project's environment variables.

A new version needs nothing by hand. The API brings the tables up to date when it starts, in the live database too: answers, guests and accounts from before stay as they are. The one new line in `render.yaml` since December, `DEPTHMAP_GOOGLE_ID_KEY`, is filled in by Render. The demo is on without a setting, and inviting real clients stays off without one. Vercel needs only `VITE_API_URL`. Its build gets the files for speech from npm.

The `live` workflow on GitHub waits for the same commit, runs the smoke script against the live API and checks that the page was built from it. It can also be started by hand on the Actions tab. Vercel builds a preview of every branch except `run-eval` and `eval-*` (`web/vercel.json`).

## Turn on the real model

These steps give every visitor the Anthropic model, for at most $5 a month.

1. In the Claude Console make a [workspace](https://platform.claude.com/settings/workspaces) for this site alone. On [Spend limits](https://platform.claude.com/spending/spend-limits), under **Workspace limits**, pick it and set a **Monthly spend limit** of $5. This limit is outside the app's code, so it holds even when the code has a bug. Set it on the workspace and not on the organization, or your other projects stop at $5 too.
2. On [API keys](https://platform.claude.com/keys/api-keys) make a key with that workspace as its **Scope**.
3. On Render open `depthmap-api`, then **Environment**. Add the key as `ANTHROPIC_API_KEY`. If `DEPTHMAP_INVITE_CODE` is in the list, delete it: while a code is set, only people who give it get the model. Save, and Render starts the app again.
4. Run `python scripts/smoke.py` with your URL. The last line has to say `anthropic provider, risk check: anthropic`. This run, and the one after each push, costs about a tenth of a cent.
5. Open the demo as Maya and save an answer. Under it the page has to say "AI sorted this answer".

To turn the model off, delete `ANTHROPIC_API_KEY` on Render.

### Therapists and clients

`DEPTHMAP_SHARING` stays off on the live site. With it on, any therapist's account can invite real people, and `docs/PENDING.md` lists what has to happen before that: a clinician, a lawyer, and agreements with the companies that store or read the answers. Everyone can use the demo without it. Migration 0011 makes the tables for both when the app starts.

### Only for people you invite

Set `DEPTHMAP_INVITE_CODE` on Render to a long random string before you add the key. `python -c "import secrets; print(secrets.token_urlsafe(16))"` prints one. People who give it get the model. The page has a box for it only in a journal from before, under **Settings**. Everyone else stays on the keyword program, and the smoke script says `fake provider`. Send the code as text, never in a link.

The phrase lists alone missed 20 of 60 sentences that say danger plainly. With `DEPTHMAP_CHECK_EVERYONE` on `"true"` in `render.yaml` the model also reads the other visitors' answers, for danger and nothing else, and the page tells them so. Change it in the file: [the next sync overwrites](https://render.com/docs/infrastructure-as-code) a change made only in the dashboard.

A new code locks nobody out: people who gave the old one keep the real model. To change one account, run this in Neon's **SQL Editor** with `true` or `false`. For all guests at once, end it with `WHERE username IS NULL`. Before you take the model away from someone, set a new code, or they can type in the old one again:

```sql
UPDATE people SET invited = false WHERE username = 'their-name';
```

### What it can cost

- An answer costs about a tenth of a cent with `claude-haiku-5-5`. In the evals it read 5,600 tokens and wrote 890 per answer, risk check included, which is $0.0010 at the [prices](https://platform.claude.com/docs/en/models/haiku-5-5/overview) of December 2026. A budget of $5 is then about 5,000 answers a month. Those answers were one paragraph with no earlier entries in the prompt; longer ones cost more.
- `DEPTHMAP_MONTHLY_BUDGET` adds up what each call cost, from its tokens and the prices in `src/depthmap/trace.py`. When the month's sum reaches the budget, new answers for the real model get a 429 until the 1st at 00:00 UTC. A flagged answer still gets the crisis lines.
- The check comes before an answer and the cost is known after it, so answers already with the model can go past the budget. At most 20 are at once. With `claude-haiku-5-5` the longest possible answer costs at most $0.06 and the longest possible question to `POST /ask` at most $0.23, so the most it can go over is about $4.60. That takes 20 people sending 5,000 emoji each at the same second to `POST /ask`, which the page does not use. With 20 of the longest answers it is about $1.20. A dearer model raises both by as much as its price is higher.
- A call that fails or times out returns no token count, so it is recorded as $0. Anthropic may still charge for it. This is one more reason for the limit in step 1.
- The app refuses to start with a budget and a model that has no price in `trace.py`, because it could not count what it costs.
- Checking a guest's answer for danger took Haiku about 1,030 tokens read and 70 written in the evals, so 1,000 of them cost about $0.14. These checks stop once the month's spending, by guests and invited people together, reaches half of the budget, so a flood of guests leaves the other half to invited people. After that the phrase lists check guests alone, and the log says so. They do not count towards the daily limit.
- `DEPTHMAP_DAILY_MODEL_ANSWERS` limits a day to 200 answers and questions together, and `DEPTHMAP_RATE_LIMIT_CLIENT_DAY` gives one address 50 of them. The 200 are counted in the database. The 50 are counted in memory, so they start again when Render restarts the app or it goes to sleep.
- A call is sent once more, a second later, when the model is busy or its server fails. A call that times out is not sent again.

## Sign in with Google

Off until you do this. If the console asks for payment details anywhere, stop: nothing here should need them. The page goes to Google and comes back, so no script of Google's runs on it. Google is asked for the `openid` scope alone, which gives an ID number and no name, email or picture. The number is stored scrambled.

1. Put this version online first. `https://depth-map-gray.vercel.app/privacy.html` has to open, because Google asks for a link to it. The button does not show yet.
2. On Render open `depthmap-api`, then **Environment**. `DEPTHMAP_GOOGLE_ID_KEY` is there, made by the last sync of `render.yaml`. Copy it to a safe place, such as a password manager. If it is ever lost or changed, nobody can be found by their Google account again. Check that `DEPTHMAP_CORS_ORIGINS` starts with `https://depth-map-gray.vercel.app`, without a `/` at the end: that is where Google sends people back to.
3. Open the [Google Cloud console](https://console.cloud.google.com) and make a new project for the live site alone. Google wants another project for testing.
4. In that project open the [Google Auth Platform](https://console.cloud.google.com/auth/overview) and choose **Get started**. App name: `Depth Map`. **User support email** is shown to everyone who signs in, so pick an address you do not mind showing. Audience: **External**. The contact address is for mail from Google to you. At the end Google asks you to agree to its policy for user data.
5. Open **Branding**. Home page: `https://depth-map-gray.vercel.app`. Privacy policy: `https://depth-map-gray.vercel.app/privacy.html`. Authorized domain: `depth-map-gray.vercel.app`. Leave the logo out. Save.
6. Open **Clients**, then **Create client**, and pick **Web application**. Leave **Authorized JavaScript origins** empty. Under **Authorized redirect URIs** add exactly this, with the `/` at the end:

   ```
   https://depth-map-gray.vercel.app/
   ```

   Choose **Create** and copy the client ID and the client secret right away. Google [shows the secret only once](https://support.google.com/cloud/answer/15549257). Keep it out of the repo and out of chats.
7. Open **Audience**. The publishing status is **Testing**. Choose **Publish app**, and it says **In production**. What the two mean is below. Leave **Data access** as it is: `openid` needs nothing there.
8. Back on Render, under **Environment**, add `DEPTHMAP_GOOGLE_CLIENT_ID` and `DEPTHMAP_GOOGLE_CLIENT_SECRET` and save both at once. With one of them the app does not start, and the version before it stays up. Wait for **Live**.
9. On Vercel, under **Environment Variables**, add `VITE_GOOGLE_CLIENT_ID` with the client ID and redeploy. The ID is not a secret. The secret never goes to Vercel.
10. Open the page in a private window and sign in with Google. Then look under Settings: it says that Google is connected. Delete that account again. Google can need [5 minutes to a few hours](https://support.google.com/cloud/answer/15549257) before a new redirect address works.

If Google shows an error that names the scope, it does not take `openid` alone, which [its reference](https://developers.google.com/identity/openid-connect/reference) leaves open. Then change `scope` in `web/src/google/trip.ts` to `openid email`. The API ignores the email and stores nothing of it, but `web/public/privacy.html`, `GoogleButton.tsx` and `GoogleSettings.tsx` say that Google gives no email, so change those sentences first.

### Testing or production

- **Testing** is for up to 100 people you list yourself. Google makes [an exception](https://support.google.com/cloud/answer/15549945) for an app that asks only who someone is, as this one does: nobody has to be listed, there is no warning, and a sign-in does not end after 7 days. It would work, but it is not meant for a public site.
- **In production** is for everyone with a Google account, and right for this site. People pick their account on Google's page and come back.
- **Verification:** an app with only basic scopes [does not have to be verified](https://support.google.com/cloud/answer/13463073), and the "Google hasn't verified this app" warning is for apps that ask for more. But until the brand is verified, Google [shows the web address in place of the name](https://support.google.com/cloud/answer/15549049). For that check you have to prove that the domain is yours, and [people report](https://discuss.google.dev/t/oauth-branding-verification-stuck-home-page-url-not-registered-despite-search-console-verification-vercel-app/396107) that an address under `vercel.app` does not pass. With a domain of your own, use **Verify branding** on the **Branding** page.

### Later

- To turn it off, delete `VITE_GOOGLE_CLIENT_ID` on Vercel and redeploy, then delete the client ID and secret on Render. Whoever has no password cannot get in while it is off. Their answers stay.
- Google [deletes a client](https://support.google.com/cloud/answer/15549257) that nobody has used for six months, 30 days after an email to you.
- If the site moves to another address, add the new redirect address in Google first, then change `DEPTHMAP_CORS_ORIGINS`.
- If the log says `DEPTHMAP_GOOGLE_ID_KEY was changed`, put the old value back. Until then nobody gets in through Google, because each of them would get a new, empty account. If the old value is gone for good, `DELETE FROM google_accounts;` in Neon's **SQL Editor** lets people start again. Accounts with a password can then connect Google again. Accounts without one can no longer be opened by anyone.
- To try it on your own machine, make a second project with the redirect address `http://localhost:5173/`. Set the three `DEPTHMAP_GOOGLE_` settings, and `VITE_GOOGLE_CLIENT_ID` in `web/.env.local`.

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

The counts are only for whoever has the admin token. A therapist could otherwise watch them go up after each answer that a client keeps. Set `DEPTHMAP_ADMIN_TOKEN` on Render under **Environment** to a long random string and keep a copy. `python -c "import secrets; print(secrets.token_urlsafe(32))"` prints one. Then, with the same token in your shell:

```bash
curl -H "Authorization: Bearer $DEPTHMAP_ADMIN_TOKEN" https://depthmap-api-xxxx.onrender.com/admin/stats
```

In PowerShell:

```powershell
Invoke-RestMethod https://depthmap-api-xxxx.onrender.com/admin/stats -Headers @{Authorization = "Bearer $env:DEPTHMAP_ADMIN_TOKEN"} | ConvertTo-Json
```

`sessions` is the number of guests and accounts with at least one answer and `answers` is the number of answers, in all and for each day in UTC. The top-level `sessions` counts each of them once, so it can be lower than the days added up. One person who is a guest on a phone and on a laptop is two sessions, and your own visits count too. Left out are people who only looked, the demo, the smoke script and deleted answers.

What people type in the feedback box is in the `feedback` table. To read it, open the project on Neon, choose **SQL Editor** and run `SELECT created_at, text FROM feedback ORDER BY id;`.

## Limits on answers

`POST /entries` and `POST /ask` together take 30 answers and questions in ten minutes from one address and 100 from everyone together. The next one gets a 429. The 429 carries the crisis lines, and the page shows them. Changes to the Map and feedback have a limit of their own, ten times as high.

The address comes from the `CF-Connecting-IP` header, which `render.yaml` names. [Cloudflare](https://developers.cloudflare.com/fundamentals/reference/http-headers/) sets it on the way to Render. Render says it uses Cloudflare but does not document the header, and this has not been checked on the live copy. If the header is missing, everyone counts as one client in the limits for ten minutes, and the limit of 50 a day for one address is off. If someone finds a way to forge it, the limit of 100 still holds.

Signing in, with Google too, and making an account share a limit of their own: 30 tries in ten minutes from one address, 10 for one username and 100 from everyone. `POST /guests` has none, because a limit there would stand between someone in danger and the crisis lines.

## Later

- To move to another database, change `DEPTHMAP_DATABASE_URL` under **Environment**. The tables are made when the app starts; the old entries stay in the old database.
- Every push to the deployed branch redeploys the web service. The image installs the versions in `constraints.txt`, so a push does not bring in a new release of a library on its own.
