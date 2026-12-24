import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";

const QUESTION = { id: "avoid-01", text: "What did you put off this week?" };
const ENTRY = {
  id: "e1",
  created_at: "2026-12-01T09:00:00Z",
  analysis: {
    themes: ["putting-off-task"],
    tone: { labels: ["uneasy"] },
    reflection: "You wrote that you put off the landlord call.",
    follow_up_question: "What happened right after that?",
  },
};
const MAP = {
  themes: [
    {
      id: "putting-off-task",
      label: "Putting off a task",
      count: 3,
      first_seen: "2026-11-01T09:00:00Z",
      last_seen: "2026-12-01T09:00:00Z",
      passages: [],
    },
  ],
};

// answers each request by its path, the way the API would
function fakeApi(entryReply: object, status = 201) {
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url).pathname;
    if (path === "/entries" && init?.method === "POST") {
      return Response.json(entryReply, { status });
    }
    return Response.json(path === "/map" ? MAP : QUESTION);
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

// jsdom does not lay out the page, so it has no scrollIntoView
beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

async function answer(text: string) {
  fireEvent.change(await screen.findByLabelText(QUESTION.text), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
}

test("sends the answer and shows the analysis and the map", async () => {
  const fetch = fakeApi(ENTRY);
  render(<App />);
  await answer("I put off the landlord call again.");

  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  expect(screen.getByText("putting off task")).toBeTruthy();
  expect(screen.getByText("Putting off a task")).toBeTruthy();
  const [, init] = fetch.mock.calls.find(([, init]) => init?.method === "POST")!;
  expect(JSON.parse(init!.body as string)).toMatchObject({
    question_id: "avoid-01",
    response: "I put off the landlord call again.",
  });
});

test("the Map comes before the question", async () => {
  fakeApi(ENTRY);
  render(<App />);
  const box = await screen.findByLabelText(QUESTION.text);
  const map = screen.getByRole("region", { name: "Map" });
  expect(map.compareDocumentPosition(box)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(document.querySelector(screen.getByText("Answer a question").getAttribute("href")!)).toBe(
    screen.getByRole("region", { name: "Question and reply" }),
  );
});

test("the page shows the emergency numbers, the notice and the theme button", async () => {
  fakeApi(ENTRY);
  render(<App />);
  await screen.findByLabelText(QUESTION.text);
  expect(screen.getByText(/^In the US, call 911/)).toBeTruthy();
  expect(screen.getByText(/It is not a medical device/)).toBeTruthy();
  expect(screen.getByRole("button", { name: /mode$/ })).toBeTruthy();
});

test("the reply gets the focus and is scrolled to", async () => {
  fakeApi(ENTRY);
  render(<App />);
  await answer("I put off the landlord call again.");

  await screen.findByText(ENTRY.analysis.reflection);
  const section = screen.getByRole("region", { name: "Question and reply" });
  await waitFor(() => expect(document.activeElement).toBe(section));
  expect(section.scrollIntoView).toHaveBeenCalled();
});

test("a flagged answer shows the fixed reply and no analysis", async () => {
  fakeApi({
    generated_by_model: false,
    paragraphs: ["This message was written in advance."],
    emergency: "If you are in danger now, call 911.",
    resources_intro: "You can reach a person at any hour of the day:",
    resources: [{ name: "988 Lifeline", contact: "call or text 988" }],
    closing: "Nothing more is asked of you.",
  });
  render(<App />);
  await answer("I have been thinking about killing myself.");

  expect(await screen.findByText("This message was written in advance.")).toBeTruthy();
  expect(screen.getByText("If you are in danger now, call 911.")).toBeTruthy();
  expect(screen.getByText(/988 Lifeline/).textContent).toMatch(/call or text 988/);
  expect(screen.queryByText("Themes")).toBeNull();
  expect(screen.queryByText("I have been thinking about killing myself.")).toBeNull();
});

test("a failed analysis is explained and the answer stays in the box", async () => {
  fakeApi({ error: "provider_error", detail: "provider failed: timeout" }, 502);
  render(<App />);
  await answer("Something happened.");

  expect((await screen.findByRole("alert")).textContent).toMatch(/your answer was not saved/);
  expect(screen.getByDisplayValue("Something happened.")).toBeTruthy();
});

test.each([
  ["too_many_requests", /not saved.*in 10 minutes/],
  ["daily_limit_reached", /not saved.*tomorrow/],
])("a limit is explained and the answer stays in the box: %s", async (error, message) => {
  fakeApi({ error, detail: "" }, 429);
  render(<App />);
  await answer("Something happened.");

  expect((await screen.findByRole("alert")).textContent).toMatch(message);
  expect(screen.getByDisplayValue("Something happened.")).toBeTruthy();
});

test("an HTML error page from the host is not blamed on the analysis", async () => {
  fakeApi({});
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

  fakeApi(ENTRY);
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
