import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { ClientRow } from "../api";
import { useClientPage, useClients, useDemo } from "../demo";
import { MAYA, pageOf } from "../fakePage";
import type { Tab } from "./ClientPageView";
import { type Place, TherapistApp } from "./TherapistApp";

vi.mock("../demo", () => ({ GONE: "Ended.", useClients: vi.fn(), useClientPage: vi.fn(), useDemo: vi.fn() }));

const row = (name: string, more: Partial<ClientRow> = {}): ClientRow => ({
  share_id: `share-${name.toLowerCase()}`,
  name,
  made_up: true,
  last_session_on: "2026-12-19",
  next_session_on: null,
  answers: 12,
  new_answers: 0,
  state: "sharing",
  stopped_on: null,
  version: "1",
  ...more,
});
const ROWS = [
  row("Ines", { next_session_on: "2027-01-14", state: "nothing_shared", answers: 0 }),
  row("Zoe"),
  row("Jonah", { next_session_on: "2027-01-08", new_answers: 3 }),
  row("Maya", { next_session_on: "2027-01-08", new_answers: 5 }),
  row("Adam"),
];

const linkTo = (to: Place) => `#t/${to.screen ?? to.share}/${to.tab ?? ""}`;
type Here = { open?: string | null; tab?: Tab; screen?: "clients" | "invite" | "settings" };

function show({ open = null, tab = "brief", screen: where = "clients" }: Here = {}) {
  return render(<TherapistApp open={open} tab={tab} screen={where} linkTo={linkTo} settings={<p>The settings</p>} />);
}

function has(clients: ClientRow[] | null, error: string | null = null, isDemo = true) {
  const retry = vi.fn();
  vi.mocked(useClients).mockReturnValue({ clients, error, retry });
  vi.mocked(useDemo).mockReturnValue((isDemo ? {} : null) as never);
  vi.mocked(useClientPage).mockReturnValue({
    page: pageOf(MAYA),
    error: null,
    retry,
    onSession: async () => {},
    onAgreed: async () => {},
    onEnd: async () => {},
  });
  return retry;
}

// what the server says, by path
function serves(replies: Record<string, unknown>) {
  const sent = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${new URL(url).pathname}`;
    return new Response(JSON.stringify(replies[key] ?? {}), { status: key in replies ? 200 : 404 });
  });
  vi.stubGlobal("fetch", sent);
  return sent;
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
  window.scrollTo = vi.fn() as never;
});
afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("a client who stopped is named without a reason, and cannot be opened", () => {
  const ended = { state: "stopped", stopped_on: "2027-01-02T12:00:00Z", version: null } as const;
  has([row("Maya", ended), row("Jonah")]);
  const { unmount } = show();
  const list = within(screen.getByRole("navigation", { name: "Clients" }));
  expect(list.getByText("Maya no longer shares with you, since Jan 2.")).toBeTruthy();
  expect(list.getAllByRole("link").map((link) => link.textContent)).toEqual(["Jonah No date "]);
  unmount();
  // with nobody else left there is a way to invite someone, and the line stays
  has([row("Maya", ended)]);
  show();
  expect(screen.getByText("Maya no longer shares with you, since Jan 2.")).toBeTruthy();
});

test("after the therapist stopped getting answers the next client is there, and the other one is not in the list", async () => {
  has(ROWS);
  // the page is the same one for every client here
  show();
  const main = within(screen.getByRole("main"));
  fireEvent.click(main.getAllByRole("button", { name: "Edit" })[0]);
  fireEvent.click(main.getByRole("button", { name: "Stop getting answers" }));
  fireEvent.click(main.getByRole("button", { name: "Stop getting answers" }));
  await waitFor(() => expect(screen.queryByRole("link", { name: /^Jonah/ })).toBeNull());
  expect(screen.getByRole("link", { name: /^Maya/ }).getAttribute("aria-current")).toBe("page");
  expect(main.queryByRole("button", { name: "Stop getting answers" })).toBeNull();
  expect(screen.getByText("You no longer get answers from Maya.")).toBeTruthy();
});

test("a page that is gone for good is no error, and cannot be asked for again", () => {
  has([row("Maya", { state: "stopped", stopped_on: "2027-01-02T12:00:00Z", version: null }), row("Jonah")]);
  const closed = { page: null, retry: vi.fn(), onSession: vi.fn(), onAgreed: vi.fn(), onEnd: vi.fn() };
  vi.mocked(useClientPage).mockReturnValue({ ...closed, error: "Ended." });
  const { unmount } = show({ open: "share-maya" });
  expect(screen.queryByRole("alert")).toBeNull();
  expect(within(screen.getByRole("main")).getByRole("status").textContent).toBe(
    "Maya no longer shares with you, since Jan 2. Their page is gone. That alone does not say why.",
  );
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  unmount();
  vi.mocked(useClientPage).mockReturnValue({ ...closed, error: "The server is busy." });
  show({ open: "share-maya" });
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("the next session comes first, then the name, and nobody is ranked by their answers", () => {
  has(ROWS);
  show();
  const links = within(screen.getByRole("navigation", { name: "Clients" })).getAllByRole("link");
  expect(links.map((link) => link.textContent)).toEqual([
    "Jonah Next Jan 8 3 new",
    "Maya Next Jan 8 5 new",
    "Ines Next Jan 14 nothing shared",
    "Adam No date ",
    "Zoe No date ",
  ]);
});

test("without a pick the page of the next session is beside the list", () => {
  has(ROWS);
  show();
  expect(useClientPage).toHaveBeenCalledWith("share-jonah");
  expect(screen.getByRole("heading", { name: /^Before your session/ })).toBeTruthy();
  expect(screen.getByRole("link", { name: /^Jonah/ }).getAttribute("aria-current")).toBe("page");
});

test("a tab of a client has an address of its own", () => {
  has(ROWS);
  show({ open: "share-maya" });
  fireEvent.click(screen.getByRole("button", { name: "Map" }));
  expect(location.hash).toBe("#t/share-maya/map");
});

function isPhone() {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("max-width"),
    addEventListener() {},
    removeEventListener() {},
  }));
}

test("on a phone the list is a screen of its own, and a client leads back to it", () => {
  isPhone();
  has(ROWS);
  show().unmount();
  show();
  expect(screen.getByRole("heading", { level: 1, name: "Clients" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: /^Before your session/ })).toBeNull();
  document.body.innerHTML = "";
  show({ open: "share-maya" });
  expect(screen.queryByRole("navigation", { name: "Clients" })).toBeNull();
  expect(screen.getByRole("link", { name: "All clients" })).toBeTruthy();
});

test("a phone says too that there is no client yet, and that a list did not load", () => {
  isPhone();
  serves({ "GET /health": { sharing: true } });
  has([], null, false);
  const { unmount } = show();
  expect(screen.getAllByRole("heading", { level: 1 }).map((title) => title.textContent)).toEqual(["No clients yet"]);
  expect(screen.getAllByRole("link", { name: "Invite a client" })[0].className).toBe("main");
  unmount();
  has(null, "The server is busy.", false);
  show();
  expect(screen.getByRole("alert").textContent).toMatch(/The server is busy/);
  expect(screen.getByRole("link", { name: "Settings" })).toBeTruthy();
});

test("the demo offers no invitation and no settings", () => {
  has(ROWS);
  show();
  expect(screen.queryByRole("link", { name: "Invite a client" })).toBeNull();
  expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
});

test("a list that did not load says why and can be asked for again", async () => {
  serves({ "GET /health": { sharing: true } });
  const retry = has(null, "The server is busy. Try again in a minute.", false);
  show();
  expect((await screen.findByRole("alert")).textContent).toMatch(/The server is busy/);
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(retry).toHaveBeenCalled();
});

test("while real clients cannot be invited, the page says so and leads to the demo", async () => {
  serves({ "GET /health": { sharing: false } });
  has(null, "Inviting real clients is switched off in this version.", false);
  show();
  expect(
    await screen.findByText(/Before that can change, a clinician and a lawyer have to review it/),
  ).toBeTruthy();
  expect(screen.getByRole("link", { name: "Open the demo" }).getAttribute("href")).toBe("#demo");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("an invitation needs the emergency line and the word of the therapist, and shows what is sent", async () => {
  const sent = serves({
    "GET /health": { sharing: true },
    "GET /therapist/invitations": [],
    "POST /therapist/invitations": {
      id: "i1",
      code: "abcd-efgh",
      emergency: "Call 911.",
      created_at: "2027-01-02T17:00:00Z",
      expires_at: "2027-01-09T17:00:00Z",
    },
    "DELETE /therapist/invitations/i1": {},
  });
  has(ROWS, null, false);
  show({ screen: "invite" });
  const line = screen.getByLabelText(/What should your client do in an emergency/) as HTMLTextAreaElement;
  const told = screen.getByRole("checkbox", { name: /optional, that an AI company processes/ }) as HTMLInputElement;
  expect(line.required && told.required).toBe(true);
  fireEvent.change(line, { target: { value: "Call 911." } });
  const reads = screen.getByRole("region", { name: "What your client will read" });
  expect(reads.textContent).toContain("Call 911.");
  expect(reads.textContent).toMatch(/You can say no, now or later, without giving a reason/);
  fireEvent.click(told);
  fireEvent.submit(line.closest("form")!);
  expect(await screen.findByText(/#invite\/abcd-efgh$/)).toBeTruthy();
  const post = sent.mock.calls.find(([, init]) => init?.method === "POST")!;
  expect(JSON.parse(post[1]!.body as string)).toEqual({ emergency: "Call 911.", told: true });
  expect(screen.getByText(/turned down looks the same as one that was not opened/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /^Take back/ }));
  await waitFor(() => expect(screen.queryByText(/#invite\//)).toBeNull());
});
