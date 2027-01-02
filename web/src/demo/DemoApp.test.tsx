import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ENTRY, FLAGGED, fakeServer, fillInBrowser, refuse } from "../fakeServer";
import { saveSession } from "../session";
import { DemoApp } from "./DemoApp";
import { forgetPeople } from "./people";
import { bodyFor, newer, pathFor, without, worldAt } from "./world";

const PREFIX = `${"f0".repeat(16)}-`;
const person = (name: string, token: string) => ({ name, token });
const PEOPLE = {
  prefix: PREFIX,
  therapist: person("Dr. Ortiz", "ortiz"),
  clients: [person("Maya", "maya"), person("Jonah", "jonah"), person("Ines", "ines")],
};
const TEXT = "I put that task off again.";

beforeEach(() => {
  fillInBrowser();
  forgetPeople();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const heading = (name: string) => screen.findByRole("heading", { level: 1, name });

function open(hash = "#demo") {
  history.replaceState(null, "", `/${hash}`);
  return render(<DemoApp />);
}

// as the server sends it: every id of the set has the prefix in front
const served = (reply: object) =>
  Response.json(
    JSON.parse(
      JSON.stringify(reply, (key, value) =>
        typeof value === "string" && /^(share-\w+|[mji]\d\d)$/.test(value) && key !== "name" ? PREFIX + value : value,
      ),
    ),
  );

// one set of made-up people, and a server that keeps what the visitor does as Maya
function demoServer(overrides: Parameters<typeof fakeServer>[0] = {}) {
  const world = worldAt(Date.now());
  const { mine, pages } = world;
  const routes: Parameters<typeof fakeServer>[0] = { "POST /demo": () => Response.json(PEOPLE, { status: 201 }) };
  for (const [share, page] of Object.entries(pages)) {
    routes[`GET /therapist/clients/${PREFIX}${share}`] = () => served(page);
    routes[`GET /me/shares/${PREFIX}${share}/preview`] = () => served(page);
  }
  const [share] = mine.Maya.sharing.shares;
  const now = new Date().toISOString();
  const release = `PUT /me/shares/${PREFIX}share-maya/answers`;
  const server = fakeServer({
    ...routes,
    "GET /me/sharing": () => served(mine.Maya.sharing),
    "GET /entries": () => served(mine.Maya.entries),
    "POST /entries": () => {
      const analysis = { themes: ["putting-off-task"], tone: null, reflection: null, follow_up_question: null };
      const entry = { ...ENTRY, id: "fresh", created_at: now, analysis };
      const question_text = mine.Maya.question!.text;
      mine.Maya.entries.unshift({ ...entry, question_text, response: TEXT, follow_up_to: null });
      return Response.json(entry, { status: 201 });
    },
    [release]: () => {
      const page = pages["share-maya"];
      const answer = { ...page.answers.at(-1)!, id: "fresh", created_at: now, text: TEXT, themes: ["putting-off-task"] };
      page.answers.push({ ...answer, asked: [], marks: {}, moment: null, change: null, sustain: null });
      page.brief.new.unshift("fresh");
      share.released.push("fresh");
      share.shown.unshift("fresh");
      return served(share);
    },
    ...overrides,
  });
  return server;
}

test("the whole demo is there while the server sleeps, and says that all of it is made up", async () => {
  let fail = (_: Error) => {};
  vi.stubGlobal("fetch", () => new Promise((_, reject) => (fail = reject)));
  open();
  expect(screen.getByRole("heading", { level: 1, name: "Before your session with Maya" })).toBeTruthy();
  const list = within(screen.getByRole("navigation", { name: "Clients" }));
  expect(list.getAllByRole("link").map((link) => link.textContent!.split(" ")[0])).toEqual(["Maya", "Jonah", "Ines"]);
  expect(screen.getByText("Demo. All people and answers are made up.")).toBeTruthy();

  press("Maya");
  expect(await screen.findByRole("textbox")).toBeTruthy();
  expect(location.hash).toBe("#demo/as/maya/");
  expect(screen.getByText("Demo. All people and answers are made up.")).toBeTruthy();
  expect(screen.getByPlaceholderText(/Demo: nothing real, please\.$/)).toBeTruthy();
  for (const [place, name] of [["Answers", "Answers"], ["Sharing", "Sharing"]]) {
    fireEvent.click(screen.getByRole("link", { name: new RegExp(`^${place}`) }));
    await heading(name);
  }
  expect(screen.getByText(/^19 answers now\. Dr\. Ortiz gets an answer only if/)).toBeTruthy();
  press("Dr. Ortiz");
  await heading("Before your session with Maya");
  // and when it does not wake up at all
  await act(async () => fail(new TypeError()));
  expect(screen.queryByRole("alert")).toBeNull();
  await heading("Before your session with Maya");
});

test("a server that answers changes nothing on the page", async () => {
  const server = demoServer();
  const { container } = open();
  const before = container.innerHTML;
  await waitFor(() => expect(server.log()).toContain(`GET /therapist/clients/${PREFIX}share-maya ortiz`));
  await act(async () => {});
  expect(container.innerHTML).toBe(before);
  expect(server.log().filter((line) => line.startsWith("POST /demo"))).toHaveLength(1);
});

test("the demo never asks with the visitor's own account", async () => {
  saveSession({ token: "own", username: "kart", side: "therapist" });
  // what an older version or someone else left
  sessionStorage.setItem("depthmap-demo", JSON.stringify({ prefix: PREFIX, therapist: {}, clients: [] }));
  const server = demoServer();
  open("#demo/as/maya/today");
  await waitFor(() => expect(server.log()).toContain("GET /entries maya"));
  press("Dr. Ortiz");
  await waitFor(() => expect(server.log()).toContain(`GET /therapist/clients/${PREFIX}share-maya ortiz`));
  expect(server.log().filter((line) => line.endsWith(" own"))).toEqual([]);
  expect(JSON.parse(localStorage.getItem("depthmap-session")!).token).toBe("own");
});

test("an answer given as Maya is on the therapist's page once she shares it", async () => {
  const server = demoServer();
  open("#demo/as/maya/today");
  fireEvent.change(screen.getByRole("textbox"), { target: { value: TEXT } });
  press("Save");
  fireEvent.click(await screen.findByRole("button", { name: "Let Dr. Ortiz see it" }));
  // the therapist's page is read again with the client's own preview, which is not logged
  await waitFor(() => expect(server.log()).toContain(`GET /me/shares/${PREFIX}share-maya/preview maya`));
  expect(server.body(`PUT /me/shares/${PREFIX}share-maya/answers`)).toEqual({ entry_id: "fresh", released: true });

  fireEvent.click(await screen.findByRole("button", { name: "See it as Dr. Ortiz" }));
  await heading("Before your session with Maya");
  const answer = document.querySelector("[data-ringed]")!;
  expect(answer.textContent).toContain(TEXT);
  expect(answer.getAttribute("data-answer")).toBe("fresh");
});

test("once Maya stops sharing, the therapist's list says so and has nothing else of her", async () => {
  const server = demoServer({ [`DELETE /me/shares/${PREFIX}share-maya`]: () => new Response(null, { status: 204 }) });
  open("#demo/as/maya/sharing");
  await waitFor(() => expect(server.log()).toContain("GET /entries maya"));
  press("Stop sharing");
  fireEvent.click(screen.getAllByRole("button", { name: "Stop sharing" }).at(-1)!);
  await waitFor(() => expect(server.log()).toContain(`DELETE /me/shares/${PREFIX}share-maya maya`));
  press("Dr. Ortiz");
  await heading("Before your session with Jonah");
  const list = within(screen.getByRole("navigation", { name: "Clients" }));
  expect(list.getByText(/^Maya/)).toBeTruthy();
  expect(document.body.textContent).not.toMatch(/Carla/);
});

test("a flagged answer changes nothing on the therapist's page", async () => {
  demoServer({ "POST /entries": () => Response.json(FLAGGED, { status: 201 }) });
  open("#demo/as/maya/today");
  const before = worldAt(Date.now()).pages["share-maya"].answers.length;
  fireEvent.change(screen.getByRole("textbox"), { target: { value: TEXT } });
  press("Save");
  expect(await screen.findByText(FLAGGED.paragraphs[0])).toBeTruthy();
  press("Dr. Ortiz");
  await heading("Before your session with Maya");
  expect(document.body.textContent).not.toContain(TEXT);
  fireEvent.click(screen.getByRole("button", { name: "Answers" }));
  await waitFor(() => expect(document.querySelectorAll("[data-answer]")).toHaveLength(before));
});

test("only a change waits for the server, and the page says what it waits for", async () => {
  vi.useFakeTimers();
  let wake = (_: Response) => {};
  demoServer({ "POST /demo": () => new Promise((resolve) => (wake = resolve)) });
  open("#demo/as/maya/today");
  await act(() => vi.advanceTimersByTimeAsync(5000));
  expect(screen.queryByText(/^Starting the server/)).toBeNull();

  fireEvent.change(screen.getByRole("textbox"), { target: { value: TEXT } });
  press("Save");
  await act(() => vi.advanceTimersByTimeAsync(1000));
  expect(screen.queryByText(/^Starting the server/)).toBeNull();
  await act(() => vi.advanceTimersByTimeAsync(1000));
  expect(screen.getByText(/^Starting the server\. This can take a minute/)).toBeTruthy();

  await act(async () => {
    wake(Response.json(PEOPLE, { status: 201 }));
    await vi.advanceTimersByTimeAsync(100);
  });
  expect(screen.queryByText(/^Starting the server/)).toBeNull();
  expect(screen.getByRole("button", { name: "Let Dr. Ortiz see it" })).toBeTruthy();
});

test("a demo that cannot start says that the answer is not saved, and keeps it", async () => {
  demoServer({ "POST /demo": () => refuse(429, "too_many_requests") });
  open("#demo/as/maya/today");
  fireEvent.change(screen.getByRole("textbox"), { target: { value: TEXT } });
  press("Save");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Not saved yet: too many tries from here. Try again in 10 minutes. Your text is still in the box.",
  );
  expect(screen.getByRole("textbox")).toHaveProperty("value", TEXT);
});

test("people who are a day old are asked for again", async () => {
  let isOld = true;
  const server = demoServer({
    "POST /entries": () => {
      isOld = false;
      return refuse(401, "not_signed_in");
    },
  });
  open("#demo/as/maya/today");
  await waitFor(() => expect(server.log()).toContain("GET /entries maya"));
  fireEvent.change(screen.getByRole("textbox"), { target: { value: TEXT } });
  press("Save");
  await waitFor(() => expect(server.log().filter((line) => line === "POST /demo")).toHaveLength(2));
  expect(isOld).toBe(false);
});

test("the saved days keep their distance from today", () => {
  const then = worldAt(Date.parse("2027-01-02T17:00:00Z"));
  const later = worldAt(Date.parse("2027-03-04T09:30:00Z"));
  const [maya, same] = [then, later].map((world) => world.pages["share-maya"]);
  const days = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 86_400_000;
  // the server counts days in UTC
  expect(days(maya.last_session_on!, same.last_session_on!)).toBe(61);
  expect(days("2027-03-04", same.next_session_on!)).toBe(days("2027-01-02", maya.next_session_on!));
  expect(days(maya.answers[0].created_at, same.answers[0].created_at)).toBeCloseTo(60 + 16.5 / 24, 5);
  expect(same.answers.map(({ text }) => text)).toEqual(maya.answers.map(({ text }) => text));
});

test("the prefix is in what the server gets, and in nothing the page sees", () => {
  expect(pathFor(PEOPLE, "/me/shares/share-maya/answers")).toBe(`/me/shares/${PREFIX}share-maya/answers`);
  // what the visitor wrote has an id of its own
  expect(pathFor(PEOPLE, "/entries/9b2f")).toBe("/entries/9b2f");
  expect(bodyFor(PEOPLE, { entry_id: "m11", released: true })).toEqual({ entry_id: `${PREFIX}m11`, released: true });
  expect(bodyFor(PEOPLE, { text: "m11" })).toEqual({ text: "m11" });
  expect(without(PEOPLE, { id: `${PREFIX}m11` })).toEqual({ id: "m11" });
});

test("a page that differs only by seconds is not drawn again", () => {
  const page = { at: "2027-01-02T17:00:00Z", text: "a", version: "one" };
  expect(newer(page, { ...page, at: "2027-01-02T17:00:09.5+00:00" })).toBe(page);
  expect(newer(page, { ...page, version: "another" })).toBe(page);
  expect(newer(page, { ...page, text: "b" })).not.toBe(page);
});
