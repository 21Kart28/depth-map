import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { ENTRY, FLAGGED, MAP, QUESTION, fakeServer, refuse } from "./fakeServer";

const GUEST = { token: "guest", username: null };

// a guest who has answered once before
function guestWithAMap(answers = {}) {
  const server = fakeServer(answers);
  server.remember(GUEST);
  return server;
}

// jsdom does not lay out the page, so it has no scrollIntoView
beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  localStorage.clear();
});

async function answer(text: string) {
  fireEvent.change(await screen.findByLabelText(QUESTION.text), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
}

test("sends the answer and shows the analysis and the map", async () => {
  const server = fakeServer();
  render(<App />);
  await answer("I put off the landlord call again.");

  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  expect(screen.getByText("putting off task")).toBeTruthy();
  expect(screen.getByRole("button", { name: /^Putting off a task, 1 answer/ })).toBeTruthy();
  expect(server.body("POST /entries")).toEqual({
    question_id: "avoid-01",
    response: "I put off the landlord call again.",
  });
});

test("an answer without a theme is not said to be on the Map", async () => {
  const entry = { ...ENTRY, analysis: { ...ENTRY.analysis, themes: [] } };
  fakeServer({ "POST /entries": () => Response.json(entry, { status: 201 }) });
  render(<App />);
  await answer("Not much happened.");

  expect(await screen.findByText(/No theme was found in it/)).toBeTruthy();
  expect(screen.queryByText(/its themes are on your Map/)).toBeNull();
});

test("the Map comes before the question", async () => {
  fakeServer();
  render(<App />);
  const box = await screen.findByLabelText(QUESTION.text);
  const map = screen.getByRole("region", { name: "Map" });
  expect(map.compareDocumentPosition(box)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(document.querySelector(screen.getByText("Answer a question").getAttribute("href")!)).toBe(
    screen.getByRole("region", { name: "Question and reply" }),
  );
});

async function markNeither() {
  fireEvent.click(await screen.findByRole("button", { name: /^Putting off a task, 1 answer/ }));
  const group = within(screen.getByRole("group", { name: "What it did for you on Dec 1" }));
  fireEvent.click(group.getByRole("button", { name: "Neither" }));
  return group.getByRole("button", { name: "Neither" });
}

test("a mark shows at once and is sent with this browser's token", async () => {
  const server = guestWithAMap();
  render(<App />);
  expect((await markNeither()).getAttribute("aria-pressed")).toBe("true");
  expect(server.log()).toContain("POST /map/actions guest");
  expect(server.body("POST /map/actions")).toEqual({
    action: "mark",
    theme_id: "putting-off-task",
    entry_ids: ["e1"],
    effect: "neither",
  });
});

test("a mark that could not be saved is taken back and explained", async () => {
  const { fetch } = guestWithAMap();
  render(<App />);
  await screen.findByRole("button", { name: /^Putting off a task, 1 answer/ });
  fetch.mockImplementationOnce(async () => new Response("", { status: 500 }));
  const neither = await markNeither();
  expect((await screen.findByRole("alert")).textContent).toMatch(/^That change was not saved/);
  await waitFor(() => expect(neither.getAttribute("aria-pressed")).toBe("false"));
});

test("the page says where a guest's answers go before there is a guest, and then what this person gets", async () => {
  const health = { provider: "fake", risk_check: "anthropic" };
  fakeServer({ "GET /health": () => Response.json(health) });
  const { unmount } = render(<App />);
  expect(await screen.findByText(/also sent to Anthropic/)).toBeTruthy();
  expect(screen.getByText(/does not reach what was sent to Anthropic/)).toBeTruthy();
  unmount();

  guestWithAMap({ "GET /health": () => Response.json({ provider: "anthropic" }) });
  render(<App />);
  expect(await screen.findByText(/keyword program/)).toBeTruthy();
  expect(screen.queryByText(/Anthropic/)).toBeNull();
});

test("two quick marks are sent one after the other, and an older Map does not undo them", async () => {
  const { fetch } = guestWithAMap();
  render(<App />);
  await screen.findByRole("button", { name: /^Putting off a task, 1 answer/ });
  const waiting: ((response: Response) => void)[] = [];
  fetch.mockImplementation(() => new Promise((resolve) => waiting.push(resolve)));
  const finish = (index: number, body: object) => act(async () => waiting[index](Response.json(body)));

  const neither = await markNeither();
  const helped = within(neither.parentElement!).getByRole("button", { name: "Helped" });
  await waitFor(() => expect(waiting).toHaveLength(1));
  await finish(0, {});
  // who this is and the Map after the first mark are on their way when the second mark is made
  expect(waiting).toHaveLength(3);
  fireEvent.click(helped);
  fireEvent.click(neither);
  await waitFor(() => expect(waiting).toHaveLength(4));
  await finish(1, {});
  await finish(2, MAP);
  expect(neither.getAttribute("aria-pressed")).toBe("true");
  await finish(3, {});
  expect(waiting).toHaveLength(5);
  await finish(4, {});
  expect(neither.getAttribute("aria-pressed")).toBe("true");
});

test("the page shows the emergency numbers, the notice and the theme button", async () => {
  fakeServer();
  render(<App />);
  await screen.findByLabelText(QUESTION.text);
  expect(screen.getByText(/^In the US, call 911/)).toBeTruthy();
  expect(screen.getByText(/It is not a medical device/)).toBeTruthy();
  expect(screen.getByRole("button", { name: /mode$/ })).toBeTruthy();
});

test("the reply gets the focus and is scrolled to", async () => {
  fakeServer();
  render(<App />);
  await answer("I put off the landlord call again.");

  await screen.findByText(ENTRY.analysis.reflection);
  const section = screen.getByRole("region", { name: "Question and reply" });
  await waitFor(() => expect(document.activeElement).toBe(section));
  expect(section.scrollIntoView).toHaveBeenCalled();
});

test("a flagged answer shows the fixed reply and no analysis", async () => {
  fakeServer({ "POST /entries": () => Response.json(FLAGGED, { status: 201 }) });
  render(<App />);
  await answer("I have been thinking about killing myself.");

  expect(await screen.findByText("This message was written in advance.")).toBeTruthy();
  expect(screen.getByText("If you are in danger now, call 911.")).toBeTruthy();
  expect(screen.getByText(/988 Lifeline/).textContent).toMatch(/call or text 988/);
  expect(screen.queryByText("Themes")).toBeNull();
  expect(screen.queryByText("I have been thinking about killing myself.")).toBeNull();
});

test("a failed analysis is explained and the answer stays in the box", async () => {
  fakeServer({ "POST /entries": () => refuse(502, "provider_error") });
  render(<App />);
  await answer("Something happened.");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toMatch(/your answer was not saved/);
  expect(alert.textContent).toMatch(/call 911 .* text 988/);
  expect(screen.getByDisplayValue("Something happened.")).toBeTruthy();
});

test.each([
  ["too_many_requests", /not saved.*in 10 minutes/],
  ["daily_limit_reached", /not saved.*tomorrow/],
  ["budget_reached", /not saved.*next month/],
])("a limit is explained and the answer stays in the box: %s", async (error, message) => {
  fakeServer({ "POST /entries": () => refuse(429, error) });
  render(<App />);
  await answer("Something happened.");

  expect((await screen.findByRole("alert")).textContent).toMatch(message);
  expect(screen.getByDisplayValue("Something happened.")).toBeTruthy();
});

test("an HTML error page from the host is not blamed on the analysis", async () => {
  fakeServer();
  render(<App />);
  await screen.findByLabelText(QUESTION.text);
  vi.stubGlobal("fetch", async () => new Response("<h1>Bad Gateway</h1>", { status: 502 }));
  await answer("Something happened.");

  expect((await screen.findByRole("alert")).textContent).toMatch(/went wrong on the server/);
});

test("when the first question does not load, it can be tried again", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toMatch(/Could not reach the server/);

  fakeServer();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByLabelText(QUESTION.text)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a long wait is explained", () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  render(<App />);
  expect(screen.getByRole("status").textContent).toBe("One moment...");
  act(() => vi.advanceTimersByTime(4000));
  expect(screen.getByRole("status").textContent).toMatch(/goes to sleep/);
});
