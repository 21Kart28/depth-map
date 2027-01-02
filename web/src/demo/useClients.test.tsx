import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../App";
import type { ClientPage, ClientRow } from "../api";
import { fakeServer, fillInBrowser, refuse } from "../fakeServer";
import { listen } from "../signals";
import { useClientPage } from "./useClients";
import { rowOf, worldAt } from "./world";

const PAGE = worldAt(Date.now()).pages["share-maya"];
const ROUTE = "GET /therapist/clients/share-maya";
const LIST = "GET /therapist/clients";

beforeEach(() => {
  fillInBrowser();
  history.replaceState(null, "", "/#clients");
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
});

// a therapist with an account, and the clients the server has right now
function open(rows: ClientRow[]) {
  const now: { rows: ClientRow[] | null; page: ClientPage } = { rows, page: PAGE };
  const server = fakeServer({
    [LIST]: () => (now.rows ? Response.json(now.rows) : refuse(401, "not_signed_in")),
    [ROUTE]: () => Response.json(now.page),
  });
  server.remember({ token: "t", username: "theo", side: "therapist" }, true, { role: "therapist", answers: 0 });
  render(<App />);
  return { ...server, now, count: (line: string) => server.log().filter((each) => each === `${line} t`).length };
}

const maya = () => screen.findByText("Before your session with Maya");

test("a client who stops sharing is gone from an open page within seconds", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { now, count } = open([rowOf(PAGE)]);
  await maya();
  await act(() => vi.advanceTimersByTimeAsync(10_000));
  expect(screen.getByText("Before your session with Maya")).toBeTruthy();
  // looking whether they still share is not another opening in the client's log
  expect(count(ROUTE)).toBe(1);

  now.rows = [{ ...rowOf(PAGE), state: "stopped", stopped_on: "2027-01-02T10:00:00Z", version: null }];
  await act(() => vi.advanceTimersByTimeAsync(10_000));
  expect(screen.queryByText("Before your session with Maya")).toBeNull();
  const words = "Maya no longer shares with you, since Jan 2. Their page is gone. That alone does not say why.";
  expect(await screen.findByText(words)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("what a client takes back is off an open page within seconds, in the same opening", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const { now, fetch } = open([rowOf(PAGE)]);
  await maya();
  expect(screen.getByText(PAGE.agenda!)).toBeTruthy();
  const reads = () => fetch.mock.calls.flatMap(([url]) => url.match(/clients\/share-maya.*/) ?? []);

  now.page = { ...PAGE, agenda: null, agenda_at: null, version: "another" };
  now.rows = [rowOf(now.page)];
  await act(() => vi.advanceTimersByTimeAsync(10_000));
  expect(screen.queryByText(PAGE.agenda!)).toBeNull();
  expect(screen.getByText("Before your session with Maya")).toBeTruthy();
  const both = ["clients/share-maya", "clients/share-maya?is_open=true"];
  expect(reads()).toEqual(both);
  // and once it has read that, it only looks
  await act(() => vi.advanceTimersByTimeAsync(20_000));
  expect(reads()).toEqual(both);
});

test("a connection that the therapist ends is ended on the server, and the list is read again", async () => {
  const server = fakeServer({ [ROUTE]: () => Response.json(PAGE) });
  server.remember({ token: "t", username: "theo", side: "therapist" }, true, { role: "therapist" });
  const changed = vi.fn();
  const stop = listen("clients changed", changed);
  const { result } = renderHook(() => useClientPage("share-maya"));
  await act(() => result.current.onEnd());
  expect(server.log()).toContain("DELETE /therapist/clients/share-maya t");
  expect(changed).toHaveBeenCalledTimes(1);
  stop();
});

test("the list is read again when the therapist comes back to the page", async () => {
  const { now, count } = open([]);
  await screen.findByText("No clients yet");
  const before = count(LIST);
  now.rows = [rowOf(PAGE)];
  document.dispatchEvent(new Event("visibilitychange"));
  await maya();
  expect(count(LIST)).toBe(before + 1);
});

test("a sign-in that ended brings the therapist back to the form", async () => {
  const { now, people } = open([]);
  await screen.findByText("No clients yet");
  now.rows = null;
  people.delete("t");
  document.dispatchEvent(new Event("visibilitychange"));
  expect(await screen.findByText("Your sign-in has ended")).toBeTruthy();
});

test("a page that cannot be read says why, and can be asked for again", async () => {
  let isDown = true;
  const server = fakeServer({
    [LIST]: () => Response.json([rowOf(PAGE)]),
    [ROUTE]: () => (isDown ? refuse(500, "broken") : Response.json(PAGE)),
  });
  server.remember({ token: "t", username: "theo", side: "therapist" }, true, { role: "therapist" });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toMatch(/went wrong on the server/);
  isDown = false;
  screen.getByRole("button", { name: "Try again" }).click();
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  await maya();
});
