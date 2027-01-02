import { act, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { signIn } from "../api";
import { fakeServer, refuse } from "../fakeServer";
import { savedSession } from "../session";

vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "123.apps.googleusercontent.com");
const { useGoogleReturn } = await import("./useGoogleReturn");
const { googleAddress } = await import("./trip");
const { setAdding, useAdding } = await import("./adding");

const SAM = { username: "google-3f9a0c11d2e4", provider: "fake", role: "client", answers: 1, token: "sams" };
const seen: string[] = [];

function Page() {
  const { state, error, guestAnswers } = useGoogleReturn();
  const adding = useAdding();
  seen.push(state);
  return (
    <p>
      {state} {error} left: {guestAnswers} {adding && "code" in adding && `adding ${adding.code}`}
    </p>
  );
}

const open = () => render(<StrictMode><Page /></StrictMode>);

async function comeBack(query: Record<string, string>, purpose: "sign in" | "add" = "sign in") {
  const state = new URL(await googleAddress(purpose)).searchParams.get("state")!;
  history.replaceState(null, "", `/?${new URLSearchParams({ state, ...query })}`);
}

const entered = (rest: object = {}) => ({
  "POST /sessions/google": () => Response.json({ ...SAM, guest_answers: 0, ...rest }, { status: 201 }),
});

beforeEach(() => {
  seen.length = 0;
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  history.replaceState(null, "", "/");
  setAdding(null);
});

test("an ordinary visit asks for nothing", () => {
  const server = fakeServer();
  open();
  expect(screen.getByText("none left: 0")).toBeTruthy();
  expect(server.log()).toEqual([]);
});

test("the code is traded once for a token, and the address is clean at once", async () => {
  const server = fakeServer(entered());
  await comeBack({ code: "c" });
  open();
  expect(screen.getByText(/^working/)).toBeTruthy();
  // never the sign-in screen for a moment
  expect(seen[0]).toBe("working");
  expect(location.search).toBe("");
  expect(await screen.findByText("none left: 0")).toBeTruthy();
  expect(savedSession()).toEqual({ token: "sams", username: SAM.username, side: "journal" });
  expect(server.log()).toEqual(["GET /health", "POST /sessions/google"]);
  expect(server.body("POST /sessions/google")).toEqual({
    code: "c",
    verifier: expect.stringMatching(/^[\w-]{43}$/),
  });
});

test("a guest's token goes along, and what stayed behind is asked about", async () => {
  const server = fakeServer(entered({ guest_answers: 2 }));
  server.remember({ token: "guest", username: null });
  await comeBack({ code: "c" });
  open();
  expect(await screen.findByText("none left: 2")).toBeTruthy();
  expect(server.log()).toContain("POST /sessions/google guest");
  expect(localStorage.getItem("depthmap-left-behind")).toContain('"guest"');
});

test("the same after a sign-in with a password", async () => {
  const server = fakeServer({
    "POST /sessions": () =>
      Response.json({ token: "karts", username: "kart", answers: 1, guest_answers: 3 }, { status: 201 }),
  });
  server.remember({ token: "guest", username: null });
  open();
  await act(() => signIn({ username: "kart", password: "correct horse battery" }));
  expect(screen.getByText("none left: 3")).toBeTruthy();
});

test("someone who stopped at Google stays who they were", async () => {
  const server = fakeServer();
  server.remember({ token: "guest", username: null });
  await comeBack({ error: "access_denied" });
  open();
  expect(await screen.findByText(/^failed You stopped at Google/)).toBeTruthy();
  expect(location.search).toBe("");
  expect(savedSession()).toEqual({ token: "guest", username: null });
  expect(server.log()).toEqual([]);
});

test("a code that someone else sent goes nowhere", async () => {
  const server = fakeServer(entered());
  await comeBack({ code: "theirs", state: "theirs" });
  open();
  expect(await screen.findByText(/^failed That sign-in did not start in this tab/)).toBeTruthy();
  expect(location.search).toBe("");
  expect(server.log()).toEqual([]);
});

test("an expired code leaves the guest signed in as before", async () => {
  const server = fakeServer({
    "POST /sessions/google": () => refuse(400, "google_sign_in_failed"),
  });
  server.remember({ token: "guest", username: null });
  await comeBack({ code: "old" });
  open();
  expect(await screen.findByText(/^failed Google did not confirm this sign-in/)).toBeTruthy();
  expect(savedSession()?.token).toBe("guest");
});

test("a server that is asleep gets a minute, and the code only once it is awake", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let asked = 0;
  const server = fakeServer({
    ...entered(),
    "GET /health": () => (++asked < 30 ? new Response("<html>", { status: 502 }) : Response.json({})),
  });
  await comeBack({ code: "c" });
  open();
  await act(() => vi.advanceTimersByTimeAsync(50_000));
  expect(screen.getByText(/^working/)).toBeTruthy();
  expect(server.log()).not.toContain("POST /sessions/google");
  await act(() => vi.advanceTimersByTimeAsync(12_000));
  expect(await screen.findByText("none left: 0")).toBeTruthy();
  expect(server.log().filter((line) => line.startsWith("POST"))).toHaveLength(1);
});

test.each([
  ["that never answers", () => new Promise<Response>(() => {})],
  ["that is down", () => Promise.reject(new TypeError("no"))],
])("a server %s is given up on", async (_, health) => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const server = fakeServer({ ...entered(), "GET /health": health });
  await comeBack({ code: "c" });
  open();
  await act(() => vi.advanceTimersByTimeAsync(95_000));
  expect(screen.getByText(/^failed The server did not answer/)).toBeTruthy();
  expect(server.log()).not.toContain("POST /sessions/google");
});

test("for an account that adds Google it opens the settings and signs nobody in", async () => {
  const server = fakeServer(entered());
  server.remember({ token: "karts", username: "kart" });
  await comeBack({ code: "c" }, "add");
  open();
  await waitFor(() => expect(screen.getByText("none left: 0 adding c")).toBeTruthy());
  expect(seen).not.toContain("working");
  expect(location.hash).toBe("#settings");
  expect(server.log()).toEqual([]);
});
