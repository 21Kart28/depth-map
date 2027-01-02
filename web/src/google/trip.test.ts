import { beforeEach, expect, test, vi } from "vitest";

vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "123.apps.googleusercontent.com");
const { clearReturn, googleAddress, readReturn } = await import("./trip");

const comeBack = (query: Record<string, string>) =>
  history.replaceState(null, "", `/?${new URLSearchParams(query)}`);

const leave = async (purpose: "sign in" | "add" = "sign in") =>
  new URL(await googleAddress(purpose)).searchParams;

beforeEach(() => {
  sessionStorage.clear();
  history.replaceState(null, "", "/");
});

test("asks Google for a number and nothing else", async () => {
  const asked = await leave();
  expect(asked.get("scope")).toBe("openid");
  expect(asked.get("redirect_uri")).toBe(`${location.origin}/`);
  expect(asked.get("code_challenge_method")).toBe("S256");
  expect(asked.get("code_challenge")).toBe(asked.get("nonce"));
  expect(asked.get("code_challenge")).toMatch(/^[\w-]{43}$/);
  const { verifier } = JSON.parse(sessionStorage.getItem("depthmap-google")!);
  expect(verifier).toMatch(/^[\w-]{43}$/);
  expect(asked.toString()).not.toContain(verifier);
});

test("no two trips have the same secrets", async () => {
  const [one, two] = [await leave(), await leave()];
  expect(one.get("state")).not.toBe(two.get("state"));
  expect(one.get("nonce")).not.toBe(two.get("nonce"));
});

test("the code is there once, and then out of the address", async () => {
  const state = (await leave("add")).get("state")!;
  comeBack({ state, code: "c", iss: "https://accounts.google.com", scope: "openid" });
  expect(readReturn()).toMatchObject({ purpose: "add", code: "c" });
  clearReturn();
  expect(location.href).toBe(`${location.origin}/`);
  expect(sessionStorage.length).toBe(0);
  expect(readReturn()).toBeNull();
});

test.each<Record<string, string>>([
  { state: "theirs", code: "theirs" },
  { state: "null", code: "theirs" },
  { state: "", code: "theirs" },
  { code: "theirs" },
  { error: "access_denied" },
])("a link that someone else made does nothing: %o", async (query) => {
  await leave();
  comeBack(query);
  expect(readReturn()).not.toHaveProperty("code");
  expect(readReturn()).toHaveProperty("error");
});

test("a sign-in from another tab says where to try again", async () => {
  const state = (await leave()).get("state")!;
  sessionStorage.clear();
  comeBack({ state, code: "c" });
  expect(readReturn()).toMatchObject({ error: expect.stringContaining("did not start in this tab") });
});

test.each([
  ["access_denied", "You stopped at Google"],
  ["invalid_scope", "Google sent you back without a sign-in"],
])("says so when Google sends nobody back: %s", async (error, words) => {
  const state = (await leave()).get("state")!;
  comeBack({ state, error });
  expect(readReturn()).toMatchObject({ error: expect.stringContaining(words) });
});

test("an address of the app's own is left alone", () => {
  history.replaceState(null, "", "/#map");
  expect(readReturn()).toBeNull();
});
