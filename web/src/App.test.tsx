import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapAction, MapResponse } from "./api";
import { App } from "./App";
import { MAP, QUESTION, fakeServer, fillInBrowser } from "./fakeServer";
import { chooseGuest } from "./session";

// the Map has tests of its own. Here it is one theme with two buttons, for what the app does with
// a change that someone makes on it
vi.mock("./MapView", () => ({
  MapView: ({ map, error, onAction }: FakeMap) => {
    const theme = map?.themes[0];
    return (
      <section aria-label="Map">
        {error && <p role="alert">{error}</p>}
        {theme &&
          (["helped", "neither"] as const).map((effect) => (
            <button
              key={effect}
              aria-pressed={theme.marks.e1 === effect}
              onClick={() => onAction({ action: "mark", theme_id: theme.id, entry_ids: ["e1"], effect })}
            >
              {effect}
            </button>
          ))}
      </section>
    );
  },
}));

type FakeMap = { map: MapResponse | null; error: string | null; onAction: (action: MapAction) => void };

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const link = (name: string) => screen.getByRole("link", { name: new RegExp(`^${name}`) });
const title = () => screen.getByRole("heading", { level: 1 });
const button = (name: string) => screen.getByRole("button", { name });
const pressed = (name: string) => button(name).getAttribute("aria-pressed");

// someone who has answered once before, on this screen
function visit(address = "", answers = {}) {
  const server = fakeServer(answers);
  server.remember({ token: "t", username: "kart" });
  history.replaceState(null, "", `/${address}`);
  render(<App />);
  return server;
}

test.each([
  ["", "Today"],
  ["#map", "Map"],
  ["#answers", "Answers"],
  ["#summary", "Summary"],
  ["#settings", "Settings"],
  ["#something-else", "Today"],
])("the address says which screen it is: %s", async (address, name) => {
  visit(address);
  expect(title().textContent).toBe(name);
  expect(document.title).toBe(`${name}, Depth Map`);
  const open = screen.getAllByRole("link").filter((item) => item.hasAttribute("aria-current"));
  expect(open.map((item) => item.textContent!.split(" ")[0])).toContain(name);
  // opening the page leaves the focus alone
  expect(document.activeElement).toBe(document.body);
  await screen.findByRole("link", { name: "Answers 1" });
});

test("another screen starts at its top with the focus on its name, and the back button works", async () => {
  visit();
  await screen.findByRole("link", { name: "Answers 1" });
  fireEvent.click(link("Settings"));
  await waitFor(() => expect(title().textContent).toBe("Settings"));
  expect(document.activeElement).toBe(title());
  expect(window.scrollTo).toHaveBeenCalledWith(0, 0);
  expect(document.title).toBe("Settings, Depth Map");

  act(() => history.back());
  await waitFor(() => expect(title().textContent).toBe("Today"));
  expect(document.activeElement).toBe(title());
});

test("what is in the box stays there on the way through the other screens", async () => {
  visit();
  fireEvent.change(await screen.findByLabelText(QUESTION.text), { target: { value: "My brother" } });
  for (const name of ["Map", "Answers", "Summary", "Settings"]) {
    fireEvent.click(link(name));
    await waitFor(() => expect(title().textContent).toBe(name));
  }
  fireEvent.click(link("Today"));
  expect(await screen.findByLabelText(QUESTION.text)).toHaveProperty("value", "My brother");
});

test("a guest is called one, and has no count before the first answer", async () => {
  chooseGuest(true);
  fakeServer();
  render(<App />);
  expect(await screen.findByText("Guest")).toBeTruthy();
  expect(link("Answers").textContent!.trim()).toBe("Answers");
});

test("a mark shows at once and is sent with this browser's token", async () => {
  const server = visit("#map");
  fireEvent.click(await screen.findByRole("button", { name: "neither" }));
  expect(pressed("neither")).toBe("true");
  await waitFor(() => expect(server.log()).toContain("POST /map/actions t"));
  expect(server.body("POST /map/actions")).toEqual({
    action: "mark",
    theme_id: "putting-off-task",
    entry_ids: ["e1"],
    effect: "neither",
  });
});

test("a mark that could not be saved is taken back and explained", async () => {
  visit("#map", { "POST /map/actions": () => new Response("", { status: 500 }) });
  fireEvent.click(await screen.findByRole("button", { name: "neither" }));
  expect((await screen.findByRole("alert")).textContent).toMatch(/^That change was not saved/);
  await waitFor(() => expect(pressed("neither")).toBe("false"));
});

test("two quick marks are sent one after the other, and an older Map does not undo them", async () => {
  const { fetch } = visit("#map");
  await screen.findByRole("button", { name: "neither" });
  const waiting: ((response: Response) => void)[] = [];
  fetch.mockImplementation(() => new Promise((resolve) => waiting.push(resolve)));
  const finish = (index: number, body: object) => act(async () => waiting[index](Response.json(body)));

  fireEvent.click(button("neither"));
  await waitFor(() => expect(waiting).toHaveLength(1));
  await finish(0, {});
  // who this is and the Map after the first mark are on their way when the second mark is made
  expect(waiting).toHaveLength(3);
  fireEvent.click(button("helped"));
  fireEvent.click(button("neither"));
  await waitFor(() => expect(waiting).toHaveLength(4));
  await finish(1, {});
  await finish(2, MAP);
  expect(pressed("neither")).toBe("true");
  await finish(3, {});
  expect(waiting).toHaveLength(5);
  await finish(4, {});
  expect(pressed("neither")).toBe("true");
});

test("a change to the Map is not sent as the person who signs in next", async () => {
  const finish: (() => void)[] = [];
  const server = visit("#map", {
    "POST /map/actions": () =>
      new Promise((done) => finish.push(() => done(Response.json({}, { status: 201 })))),
  });
  const sent = () => server.log().filter((line) => line.startsWith("POST /map/actions")).length;
  fireEvent.click(await screen.findByRole("button", { name: "helped" }));
  fireEvent.click(button("neither"));
  await waitFor(() => expect(sent()).toBe(1));
  fireEvent.click(link("Settings"));
  fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  localStorage.setItem("depthmap-session", JSON.stringify({ token: "other", username: "other" }));
  finish[0]();
  await new Promise((done) => setTimeout(done, 50));
  expect(sent()).toBe(1);
});

test("the first page uses the people of the demo, with names for their themes and no ids", () => {
  fakeServer();
  history.replaceState(null, "", "/");
  const { container } = render(<App />);
  expect(title().textContent).toBe("Understand your clients in their own words.");
  expect(screen.getByText("Maya wants to talk about")).toBeTruthy();
  expect(container.textContent).not.toMatch(/holding-back|work-or-school/);
});
