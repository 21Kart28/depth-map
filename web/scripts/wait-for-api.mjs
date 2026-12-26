// Vercel builds the page in under a minute and Render the API in several, and a new page on the
// old API misfiles answers. So a production build waits here until the API runs the same commit.
// When it never does, the build fails and the old page stays up.
const { VERCEL_ENV, VERCEL_GIT_COMMIT_SHA: commit, VITE_API_URL: api } = process.env;
const minutes = Number(process.env.WAIT_MINUTES ?? 20);
const seconds = Number(process.env.WAIT_SECONDS ?? 10);

if (VERCEL_ENV !== "production") process.exit(0);
const end = Date.now() + minutes * 60_000;
for (;;) {
  // a sleeping or restarting API gives an error or a page from its host: both count as not yet
  const live = await fetch(`${api}/health`, { signal: AbortSignal.timeout(30_000) })
    .then((reply) => reply.json())
    .then((health) => health.commit, () => null);
  if (live === commit) break;
  if (Date.now() >= end) {
    console.error(`after ${minutes} minutes ${api} runs ${live} and not ${commit}`);
    process.exit(1);
  }
  console.log(`${api} runs ${live}, waiting for ${commit}`);
  await new Promise((resolve) => setTimeout(resolve, seconds * 1000));
}
