// @vitest-environment node
import { execFile } from "node:child_process";
import { createServer } from "node:http";
import { fileURLToPath } from "node:url";
import { expect, test } from "vitest";

const SCRIPT = fileURLToPath(new URL("wait-for-api.mjs", import.meta.url));

// runs the script against an API that reports each commit in turn and then stays on the last one
async function wait(commits, env = {}) {
  let asked = 0;
  const server = createServer((_, reply) =>
    reply.end(JSON.stringify({ commit: commits[Math.min(asked++, commits.length - 1)] })),
  );
  await new Promise((resolve) => server.listen(0, resolve));
  const code = await new Promise((resolve) =>
    execFile(
      process.execPath,
      [SCRIPT],
      {
        env: {
          VERCEL_ENV: "production",
          VERCEL_GIT_COMMIT_SHA: "new",
          VITE_API_URL: `http://localhost:${server.address().port}`,
          WAIT_SECONDS: "0.02",
          ...env,
        },
      },
      (error) => resolve(error ? error.code : 0),
    ),
  );
  server.close();
  return { code, asked };
}

test("a production build waits until the API runs its commit", async () => {
  expect(await wait(["old", "old", "new"])).toEqual({ code: 0, asked: 3 });
});

test("the build fails when the API does not get there in time", async () => {
  const { code, asked } = await wait(["old"], { WAIT_MINUTES: "0.002" });
  expect(code).toBe(1);
  expect(asked).toBeGreaterThan(1);
});

test("a preview build does not wait", async () => {
  expect(await wait(["old"], { VERCEL_ENV: "preview" })).toEqual({ code: 0, asked: 0 });
});
