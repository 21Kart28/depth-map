import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapResponse } from "./api";
import { Board } from "./Board";
import { Demo } from "./Demo";
import { MAP, fakeServer, fillInBrowser, reads, refuse } from "./fakeServer";
import { IN_DANGER } from "./Notice";
import { saveSession } from "./session";
import { Therapist } from "./Therapist";

const PEOPLE = {
  therapist: { name: "Dr. Ortiz", token: "t" },
  patients: [
    { name: "Maya", token: "m" },
    { name: "Ines", token: "i" },
  ],
};
const MAYA = {
  share_id: "s1",
  name: "Maya",
  made_up: true,
  themes: 1,
  shared_since: "2026-12-01T09:00:00Z",
  changed_at: "2026-12-01T09:00:00Z",
};
const SHARED = {
  name: "Maya",
  made_up: true,
  themes: [{ id: "putting-off-task", label: "Putting off a task" }],
  map: MAP,
  changed_at: MAYA.changed_at,
};
// two themes, a mark and a connection, so every control that changes a Map would have a place
const FULL = {
  ...MAP,
  themes: [
    { ...MAP.themes[0], marks: { e1: "helped" } },
    { ...MAP.themes[0], id: "holding-back", label: "Holding something back" },
  ],
  links: [{ source: "putting-off-task", target: "holding-back", label: "helps with", drawn_at: "" }],
} as unknown as MapResponse;
const GONE = "Maya no longer shares with you, so their Map is off this page.";

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const theme = () => screen.queryByRole("button", { name: /^Putting off a task, 1 answer/ });

// what the demo asks for. patients is read at each request, so a test can change it
function demoServer(answers = {}) {
  const server = fakeServer({
    "POST /demo": () => Response.json(PEOPLE, { status: 201 }),
    "GET /therapist/patients": () => Response.json(server.patients),
    "GET /therapist/patients/s1/map": () => Response.json(SHARED),
    "GET /me/sharing": () => Response.json({ allowed: true, choices: [], shares: [], views: [] }),
    ...answers,
  }) as ReturnType<typeof fakeServer> & { patients: object[] };
  server.patients = [MAYA];
  return server;
}

async function openMaya() {
  fireEvent.click(await screen.findByRole("button", { name: "Maya" }));
  await waitFor(() => expect(theme()).toBeTruthy());
}

const aPollLater = () => act(() => vi.advanceTimersByTimeAsync(10_000));

beforeEach(() => {
  fillInBrowser();
  // the timers wait for the test, and the clock still runs for findBy and waitFor
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  vi.useRealTimers();
  localStorage.clear();
  sessionStorage.clear();
});

test("the demo says made up on every page, and makes its people once", async () => {
  const server = demoServer();
  render(<Demo />);
  expect(screen.getByText("These people are made up")).toBeTruthy();
  expect(await screen.findByRole("heading", { name: "People who share with you" })).toBeTruthy();
  expect(screen.getByText("These people are made up")).toBeTruthy();
  expect(screen.getByText(/page of Dr. Ortiz, a made-up therapist/)).toBeTruthy();

  await openMaya();
  expect(screen.getByRole("heading", { name: "Maya, made up" })).toBeTruthy();

  fireEvent.click(button("Maya, patient"));
  expect(await screen.findByRole("heading", { name: "Sharing with a therapist" })).toBeTruthy();
  expect(screen.getByText("These people are made up")).toBeTruthy();
  expect(screen.getByText(/page of Maya, a made-up patient/)).toBeTruthy();
  expect(theme()).toBeNull();
  expect(server.log().filter((line) => line === "POST /demo")).toHaveLength(1);
});

test("each page asks with the token of its person, and the visitor's own session is untouched", async () => {
  saveSession({ token: "mine", username: "kart" });
  const before = { ...localStorage };
  const server = demoServer();
  render(<Demo />);
  await openMaya();
  fireEvent.click(button("Ines, patient"));
  await screen.findByRole("heading", { name: "Sharing with a therapist" });

  expect(server.log()).toEqual([
    "POST /demo",
    "GET /therapist/patients t",
    "GET /therapist/patients/s1/map t",
    "GET /me/sharing i",
  ]);
  expect({ ...localStorage }).toEqual(before);
});

test("a reload keeps the same made-up people", async () => {
  const server = demoServer();
  const { unmount } = render(<Demo />);
  await screen.findByRole("button", { name: "Maya" });
  unmount();
  render(<Demo />);
  await screen.findByRole("button", { name: "Maya" });
  expect(server.log().filter((line) => line === "POST /demo")).toHaveLength(1);
});

test("people the server no longer knows are made again", async () => {
  sessionStorage.setItem("depthmap-demo", JSON.stringify({ ...PEOPLE, therapist: { name: "Dr. Ortiz", token: "old" } }));
  let asked = 0;
  const server = demoServer({
    "GET /therapist/patients": () => (asked++ ? Response.json([MAYA]) : refuse(401, "not_signed_in")),
  });
  render(<Demo />);
  await screen.findByRole("button", { name: "Maya" });
  expect(server.log()).toEqual(["GET /therapist/patients old", "POST /demo", "GET /therapist/patients t"]);
});

test.each([
  "not json",
  "{}",
  JSON.stringify({ ...PEOPLE, therapist: { name: "Dr. Ortiz" } }),
  JSON.stringify({ ...PEOPLE, patients: [{ name: "Maya" }] }),
  JSON.stringify({ therapist: PEOPLE.therapist }),
])("a damaged entry %s counts as none, and nothing is asked with the visitor's own token", async (entry) => {
  saveSession({ token: "mine", username: "kart" });
  sessionStorage.setItem("depthmap-demo", entry);
  const server = demoServer();
  render(<Demo />);
  await openMaya();
  fireEvent.click(button("Maya, patient"));
  await screen.findByRole("heading", { name: "Sharing with a therapist" });
  expect(server.log()).toEqual([
    "POST /demo",
    "GET /therapist/patients t",
    "GET /therapist/patients/s1/map t",
    "GET /me/sharing m",
  ]);
});

test("the demo that cannot start says so, still under the made-up bar", async () => {
  demoServer({ "POST /demo": () => refuse(503, "service_unavailable") });
  render(<Demo />);
  expect((await screen.findByRole("alert")).textContent).toMatch(/server is busy/);
  expect(screen.getByText("These people are made up")).toBeTruthy();
  expect(button("Try again")).toBeTruthy();
});

test("the therapist's page says what it does not show, with the crisis lines", async () => {
  demoServer();
  render(<Therapist token="t" onLost={vi.fn()} />);
  await screen.findByRole("button", { name: "Maya" });
  expect(screen.getByText(/^You see only what a person chose to share\. There may be more/)).toBeTruthy();
  expect(screen.getByText(/does not show whether an answer was flagged for danger/)).toBeTruthy();
  expect(screen.getByText(/Nobody watches this page, and it sends no alerts/)).toBeTruthy();
  expect(screen.getByText(reads(IN_DANGER))).toBeTruthy();
});

test("a person's Map opens with its shared themes above it, and cannot be changed", async () => {
  demoServer({ "GET /therapist/patients/s1/map": () => Response.json({ ...SHARED, map: FULL }) });
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();
  const shared = screen.getByRole("heading", { name: "Shared themes" });
  expect(shared.nextElementSibling!.textContent).toBe("Putting off a task");
  expect(screen.queryByRole("button", { name: "One-page summary" })).toBeNull();

  fireEvent.click(theme()!);
  const panel = within(screen.getByRole("complementary", { name: "Details" }));
  expect(panel.getByText(/^In 1 of 1 answer/)).toBeTruthy();
  expect(panel.getByText("Dec 1, marked: helped")).toBeTruthy();
  expect(panel.getByText("Connections the person drew")).toBeTruthy();
  expect(panel.getAllByRole("button").map((control) => control.textContent)).toEqual(["Close"]);
});

test("a read-only Map has no mark, connection, rename or remove control", () => {
  const { unmount } = render(<Board map={FULL} onAction={vi.fn()} onSummary={vi.fn()} />);
  fireEvent.click(theme()!);
  for (const name of ["Helped", "Remove", "Rename", "Add connection", "Take it off my Map"]) {
    expect(within(screen.getByRole("complementary")).getByRole("button", { name })).toBeTruthy();
  }
  expect(button("One-page summary")).toBeTruthy();
  unmount();

  render(<Board map={FULL} readOnly />);
  fireEvent.click(theme()!);
  const panel = within(screen.getByRole("complementary"));
  expect(panel.getAllByRole("button").map((control) => control.textContent)).toEqual(["Close"]);
  expect(panel.queryByRole("textbox")).toBeNull();
  expect(panel.queryByRole("combobox")).toBeNull();
  expect(panel.queryByRole("group")).toBeNull();
  expect(screen.queryByRole("button", { name: "One-page summary" })).toBeNull();
});

test("a share that was taken back is off the page at the next poll", async () => {
  const server = demoServer();
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();
  await aPollLater();
  expect(theme()).toBeTruthy();

  server.patients = [];
  await aPollLater();
  expect(theme()).toBeNull();
  expect(screen.queryByText("I put off the call.")).toBeNull();
  expect(screen.getByRole("status").textContent).toBe(GONE);
  expect(screen.queryByRole("button", { name: "Maya" })).toBeNull();
  // the Map was asked for once, so the log the patient reads has one line
  expect(server.log().filter((line) => line.endsWith("/map t"))).toHaveLength(1);
});

test("the window getting the focus asks again, without waiting for the poll", async () => {
  const server = demoServer();
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();
  server.patients = [];
  fireEvent.focus(window);
  await waitFor(() => expect(theme()).toBeNull());
  expect(screen.getByRole("status").textContent).toBe(GONE);
});

test("a Map that is on its way when access ends never shows", async () => {
  let arrive = (_: Response) => {};
  const late = new Promise<Response>((resolve) => (arrive = resolve));
  const server = demoServer({ "GET /therapist/patients/s1/map": () => late });
  render(<Therapist token="t" onLost={vi.fn()} />);
  fireEvent.click(await screen.findByRole("button", { name: "Maya" }));
  server.patients = [];
  await aPollLater();
  await act(async () => arrive(Response.json(SHARED)));
  expect(theme()).toBeNull();
  expect(screen.getByRole("status").textContent).toBe(GONE);
});

test("when the shared themes change, the old Map goes and the new one is asked for", async () => {
  let map: object = SHARED;
  const server = demoServer({ "GET /therapist/patients/s1/map": () => Response.json(map) });
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();

  const themes = [{ id: "holding-back", label: "Holding something back" }];
  map = { ...SHARED, themes, map: { ...MAP, themes: [], moments: [] } };
  server.patients = [{ ...MAYA, changed_at: "2026-12-02T09:00:00Z" }];
  await aPollLater();
  expect(theme()).toBeNull();
  expect(await screen.findByText(/^No answer is shared yet/)).toBeTruthy();
  expect(server.log().filter((line) => line.endsWith("/map t"))).toHaveLength(2);
});

test.each([404, 401])("a Map the server answers with %i is cleared", async (status) => {
  let taken = false;
  const onLost = vi.fn();
  demoServer({
    "GET /therapist/patients/s1/map": () =>
      taken ? refuse(status, "not_found", { detail: "patient not found" }) : Response.json(SHARED),
  });
  render(<Therapist token="t" onLost={onLost} />);
  await openMaya();
  taken = true;
  fireEvent.click(button("Maya"));
  await waitFor(() => expect(screen.queryByRole("heading", { name: "Maya, made up" })).toBeNull());
  expect(theme()).toBeNull();
  expect(onLost).toHaveBeenCalledTimes(status === 401 ? 1 : 0);
});

test("a list that cannot be read says so and leaves the Map until the next try", async () => {
  let down = false;
  demoServer({
    "GET /therapist/patients": () => (down ? Promise.reject(new TypeError()) : Response.json([MAYA])),
  });
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();
  down = true;
  await aPollLater();
  expect(screen.getByRole("status").textContent).toMatch(/could not ask who still shares/);
  down = false;
  await aPollLater();
  expect(screen.getByRole("status").textContent).toBe("");
  expect(theme()).toBeTruthy();
});

test("after two polls in a row that fail, the Map is off the page", async () => {
  let down = false;
  demoServer({
    "GET /therapist/patients": () => (down ? Promise.reject(new TypeError()) : Response.json([MAYA])),
  });
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();
  down = true;
  await aPollLater();
  expect(theme()).toBeTruthy();
  await aPollLater();
  expect(theme()).toBeNull();
  expect(screen.queryByText("I put off the call.")).toBeNull();
  expect(screen.queryByRole("heading", { name: "Maya, made up" })).toBeNull();
  expect(screen.getByRole("status").textContent).toMatch(/could not ask who still shares/);
});

test("a poll that works between two that fail keeps the Map", async () => {
  let down = false;
  demoServer({
    "GET /therapist/patients": () => (down ? Promise.reject(new TypeError()) : Response.json([MAYA])),
  });
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();
  for (down of [true, false, true]) await aPollLater();
  expect(theme()).toBeTruthy();
});

test("an invite code adds the person and opens their Map", async () => {
  const server = demoServer({
    "POST /therapist/patients": () => {
      server.patients = [MAYA];
      return Response.json(MAYA, { status: 201 });
    },
  });
  server.patients = [];
  render(<Therapist token="t" onLost={vi.fn()} />);
  await screen.findByText(/^Nobody yet/);
  const box = screen.getByLabelText<HTMLInputElement>("Invite code from a person");
  fireEvent.change(box, { target: { value: "k3Yw-code" } });
  fireEvent.submit(box.form!);
  await waitFor(() => expect(theme()).toBeTruthy());
  expect(server.body("POST /therapist/patients")).toEqual({ code: "k3Yw-code" });
  expect(server.log()).toContain("POST /therapist/patients t");
  expect(box.value).toBe("");
  expect(button("Maya").getAttribute("aria-pressed")).toBe("true");
});

test("a wrong invite code says so", async () => {
  demoServer({ "POST /therapist/patients": () => refuse(404, "wrong_share_code") });
  render(<Therapist token="t" onLost={vi.fn()} />);
  const box = await screen.findByLabelText<HTMLInputElement>("Invite code from a person");
  fireEvent.change(box, { target: { value: "nope" } });
  fireEvent.submit(box.form!);
  expect((await screen.findByRole("alert")).textContent).toMatch(/^That code is not right/);
});

test("taking a person off the list asks first", async () => {
  const sure = vi.spyOn(window, "confirm").mockReturnValue(false);
  const server = demoServer();
  render(<Therapist token="t" onLost={vi.fn()} />);
  await openMaya();
  fireEvent.click(button("Take off my list"));
  expect(theme()).toBeTruthy();

  sure.mockReturnValue(true);
  server.patients = [];
  fireEvent.click(button("Take off my list"));
  expect(theme()).toBeNull();
  await waitFor(() => expect(screen.queryByRole("button", { name: "Maya" })).toBeNull());
  expect(server.log()).toContain("DELETE /therapist/patients/s1 t");
});
