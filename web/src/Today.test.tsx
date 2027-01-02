import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import bank from "../../src/depthmap/data/questions.v2.json";
import { App } from "./App";
import { IN_DANGER } from "./crisis";
import { ENTRY, FLAGGED, QUESTION, fakeServer, fillInBrowser, reads, refuse } from "./fakeServer";
import { chooseGuest, saveSession } from "./session";
import { FIRST } from "./shell/useJournal";

const GUEST = { token: "guest", username: null };

// a guest who has answered once before
function guestWithAMap(answers = {}) {
  const server = fakeServer(answers);
  server.remember(GUEST);
  return server;
}

beforeEach(() => {
  fillInBrowser();
  chooseGuest(true);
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

test("sends the answer and shows the reply and what it added to the Map", async () => {
  const server = fakeServer();
  render(<App />);
  await answer("I put off the landlord call again.");

  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  const reply = within(screen.getByRole("region", { name: "Reply" }));
  const added = "Added to your Map: Putting things off (first time)";
  expect((await reply.findByRole("link", { name: added })).getAttribute("href")).toBe("#map");
  // the keyword program wrote it, so there is one of an AI model to compare it with
  expect(screen.getByRole("button", { name: "See a recorded reply from an AI model" })).toBeTruthy();
  expect(server.body("POST /entries")).toEqual({
    question_id: "avoid-01",
    response: "I put off the landlord call again.",
  });
});

test("the question in the page is the first one the bank gives a new visitor", () => {
  const first = bank.questions.find((question) => !question.clinician_gated)!;
  expect(FIRST).toMatchObject({
    to: { question_id: first.id },
    framing: first.framing,
    text: first.question,
  });
});

test("the first question is there before the server answers, and stays once something is typed", async () => {
  let arrive = (_: Response) => {};
  const next = new Promise<Response>((resolve) => (arrive = resolve));
  const server = fakeServer({ "GET /questions/next": () => next });
  render(<App />);
  const box = screen.getByLabelText(FIRST.text);
  fireEvent.change(box, { target: { value: "My brother called late." } });
  await act(async () => arrive(Response.json(QUESTION)));
  expect(screen.getByLabelText(FIRST.text)).toBe(box);
  fireEvent.click(button("Send"));
  await screen.findByText(ENTRY.analysis.reflection);
  expect(server.body("POST /entries")).toMatchObject(FIRST.to);
});

test("an answer can be sent before the first load ends, and the late question changes nothing", async () => {
  let arrive = (_: Response) => {};
  const late = new Promise<Response>((resolve) => (arrive = resolve));
  const server = guestWithAMap({ "GET /questions/next": () => late });
  server.people.get("guest")!.provider = "anthropic";
  render(<App />);
  fireEvent.change(screen.getByLabelText(FIRST.text), { target: { value: "My brother called." } });
  fireEvent.click(button("Send"));
  const box = await screen.findByLabelText(ASKED_BACK);
  await act(async () => arrive(Response.json(QUESTION)));
  expect(screen.getByLabelText(ASKED_BACK)).toBe(box);
  expect(screen.getByText(ENTRY.analysis.reflection)).toBeTruthy();
});

test("the first load does not end the wait for an answer", async () => {
  let arrive = (_: Response) => {};
  const late = new Promise<Response>((resolve) => (arrive = resolve));
  fakeServer({ "GET /questions/next": () => late, "POST /entries": () => new Promise(() => {}) });
  render(<App />);
  fireEvent.change(screen.getByLabelText(FIRST.text), { target: { value: "My brother called." } });
  fireEvent.click(button("Send"));
  await act(async () => arrive(Response.json(QUESTION)));
  expect(button("Sending...").disabled).toBe(true);
  expect(screen.getByText("Reading your answer...")).toBeTruthy();
  expect(screen.getByLabelText(FIRST.text)).toHaveProperty("readOnly", true);
});

test("a made-up answer can be filled in, and is not sent by that", async () => {
  const server = fakeServer({ "GET /questions/next": () => new Promise(() => {}) });
  render(<App />);
  fireEvent.click(button("Use an example"));
  const box = screen.getByLabelText<HTMLTextAreaElement>(FIRST.text);
  expect(box.value).toMatch(/^I wanted my sister/);
  expect(document.activeElement).toBe(box);
  expect(screen.queryByRole("button", { name: "Use an example" })).toBeNull();
  expect(server.log().filter((line) => line.startsWith("POST"))).toEqual([]);
});

test("a question can be skipped before anything is typed, and does not come back", async () => {
  const ids = ["avoid-02", "avoid-03"];
  const server = fakeServer({
    "GET /questions/next": () => {
      const id = asked().length > 1 ? ids[asked().length - 2] : QUESTION.id;
      return Response.json({ id, text: `Question ${id}` });
    },
  });
  const asked = () => server.fetch.mock.calls.map(([url]) => url).filter((url) => url.includes("/next"));
  render(<App />);
  await screen.findByLabelText("Question avoid-01");
  fireEvent.click(button("Skip"));
  const box = await screen.findByLabelText("Question avoid-02");
  await waitFor(() => expect(button("Skip").disabled).toBe(false));
  fireEvent.click(button("Skip"));
  await screen.findByLabelText("Question avoid-03");
  expect(asked().at(-1)).toMatch(/next\?skip=avoid-01&skip=avoid-02$/);
  expect(box.isConnected).toBe(false);

  fireEvent.change(screen.getByRole("textbox", { name: /avoid-03/ }), { target: { value: "My" } });
  expect(screen.queryByRole("button", { name: "Skip" })).toBeNull();
});

test("Ctrl+Enter sends once, and not from an empty box", async () => {
  const server = fakeServer();
  render(<App />);
  const box = await screen.findByLabelText(QUESTION.text);
  fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
  fireEvent.change(box, { target: { value: "My brother called." } });
  fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
  fireEvent.keyDown(box, { key: "Enter", metaKey: true });
  await screen.findByText(ENTRY.analysis.reflection);
  expect(server.log().filter((line) => line.startsWith("POST /entries"))).toHaveLength(1);
});

test("a full box says that the rest was left out", async () => {
  fakeServer();
  render(<App />);
  const box = await screen.findByLabelText(QUESTION.text);
  fireEvent.change(box, { target: { value: "a".repeat(4999) } });
  expect(screen.queryByText(/The box holds/)).toBeNull();
  fireEvent.change(box, { target: { value: "a".repeat(5000) } });
  expect(
    screen.getByText("The box holds 5,000 characters. Anything after that was left out."),
  ).toBeTruthy();
});

test("the reply leads to the Map, and is still there on the way back", async () => {
  fakeServer();
  render(<App />);
  await answer("I put off the landlord call again.");
  fireEvent.click(await screen.findByRole("link", { name: /^Added to your Map/ }));
  expect(await screen.findByRole("region", { name: "Map" })).toBeTruthy();
  const title = () => screen.getByRole("heading", { level: 1 });
  expect(document.activeElement).toBe(title());

  fireEvent.click(screen.getByRole("link", { name: "Today" }));
  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  // it was read before, so the focus is on the name of the screen and not on the reply
  expect(document.activeElement).toBe(title());
});

test("a long answer shows its start above the reply, and all of it after a click", async () => {
  fakeServer();
  render(<App />);
  const long = "I waited for the bus. ".repeat(40).trim();
  await answer(long);
  await screen.findByText(ENTRY.analysis.reflection);
  const sent = () => document.querySelector(".sent blockquote")!.textContent!;
  expect(sent().length).toBeLessThan(410);
  fireEvent.click(button("Show all of it"));
  expect(sent()).toBe(long);
});

test("an answer without a theme is not said to be on the Map", async () => {
  const entry = { ...ENTRY, analysis: { ...ENTRY.analysis, themes: [] } };
  fakeServer({ "POST /entries": () => Response.json(entry, { status: 201 }) });
  render(<App />);
  await answer("Not much happened.");

  expect(await screen.findByText("Saved. Nothing new for your Map this time.")).toBeTruthy();
  expect(screen.queryByText(/Added to your Map/)).toBeNull();
});

test("a reply without a word for the tone has no empty line", async () => {
  const entry = { ...ENTRY, analysis: { ...ENTRY.analysis, tone: { ...ENTRY.analysis.tone, labels: [] } } };
  fakeServer({ "POST /entries": () => Response.json(entry, { status: 201 }) });
  render(<App />);
  await answer("Not much happened.");
  await screen.findByRole("heading", { name: "Reply" });
  expect(screen.queryByText(/Tone/)).toBeNull();
});

test("the page says where a guest's answers go before there is a guest, and then what this person gets", async () => {
  const health = { provider: "fake", risk_check: "anthropic" };
  fakeServer({ "GET /health": () => Response.json(health) });
  const { unmount } = render(<App />);
  expect(await screen.findByText(/also sent to Anthropic/)).toBeTruthy();
  unmount();

  guestWithAMap({ "GET /health": () => Response.json({ provider: "anthropic" }) });
  render(<App />);
  expect(await screen.findByText(/keyword program/)).toBeTruthy();
  expect(screen.queryByText(/Anthropic/)).toBeNull();
});

test("until the server says what reads the answers, the page names Anthropic, and Send works", async () => {
  const never = () => new Promise<Response>(() => {});
  guestWithAMap({ "GET /health": never, "GET /me": never });
  render(<App />);
  expect(screen.getByText(/^Your answer is sent to Anthropic/)).toBeTruthy();
  await answer("I put off the landlord call again.");
  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
});

test("the numbers for danger and the notice are under the box", async () => {
  fakeServer();
  render(<App />);
  const box = await screen.findByLabelText(QUESTION.text);
  expect(box.compareDocumentPosition(crisisLine())).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(screen.getByText(/This is not a medical device/)).toBeTruthy();
  fireEvent.click(button("Outside the US"));
  expect(screen.getByRole("dialog", { name: "Crisis lines" })).toBeTruthy();
});

test("only a guest without answers is told that no clinician has checked this", async () => {
  fakeServer();
  render(<App />);
  expect(screen.getByText(/no clinician has checked/)).toBeTruthy();
  await answer("Something happened.");
  await screen.findByText(/^Added to your Map.*first time/);
  fireEvent.click(button("Next question"));
  await screen.findByLabelText(QUESTION.text);
  expect(screen.queryByText(/no clinician has checked/)).toBeNull();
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
  // the focus is on the reply alone, so a screen reader reads it out
  expect(document.activeElement).toBe(screen.getByRole("region", { name: "Message" }));
  expect(screen.getByText(reads("If you are in danger now, call 911."))).toBeTruthy();
  expect(screen.getByText(/988 Lifeline/).textContent).toMatch(/call or text 988/);
  expect(screen.queryByRole("region", { name: "Reply" })).toBeNull();
  expect(screen.queryByText(/Added to your Map/)).toBeNull();
  expect(screen.queryByText("I have been thinking about killing myself.")).toBeNull();
});

test("a failed analysis is explained and the answer stays in the box", async () => {
  fakeServer({ "POST /entries": () => refuse(502, "provider_error") });
  render(<App />);
  await answer("Something happened.");

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toMatch(/your answer was not saved/);
  expect(alert.textContent).toMatch(/call 911 .* text 988/);
  expect(document.activeElement).toBe(screen.getByDisplayValue("Something happened."));
});

test.each([
  ["too_many_requests", /^Not saved.*in 10 minutes/],
  ["daily_limit_reached", /not saved.*tomorrow/],
  ["budget_reached", /not saved.*next month.*recorded reply under Settings.*example Map/],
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

test("without a server the first question still shows, and sending is the next try", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toMatch(/Could not reach the server/);

  fakeServer();
  fireEvent.change(screen.getByLabelText(FIRST.text), { target: { value: "Something happened." } });
  fireEvent.click(button("Send"));
  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a first load that failed can be tried again, and keeps what was typed", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  render(<App />);
  fireEvent.change(screen.getByLabelText(FIRST.text), { target: { value: "Something happened." } });
  await screen.findByRole("alert");

  fakeServer({ "GET /health": () => Response.json({ provider: "anthropic" }) });
  fireEvent.click(button("Try again"));
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(await screen.findByText(/Your answer is sent to Anthropic/)).toBeTruthy();
  expect(screen.getByLabelText(FIRST.text)).toHaveProperty("value", "Something happened.");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("when the next question does not load, it can be tried again", async () => {
  const { fetch } = fakeServer();
  render(<App />);
  await answer("I put off the landlord call again.");
  await waitFor(() => expect(button("Next question").disabled).toBe(false));
  fetch.mockImplementationOnce(async () => {
    throw new TypeError("Failed to fetch");
  });
  fireEvent.click(button("Next question"));
  expect((await screen.findByRole("alert")).textContent).toMatch(/Could not reach the server/);
  fireEvent.click(button("Try again"));
  expect(await screen.findByLabelText(QUESTION.text)).toBeTruthy();
});

test("a long wait is explained", () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  // without a guest, the next tests would wait for the one asked for here
  saveSession(GUEST);
  render(<App />);
  expect(waiting()).toBe("One moment...");
  act(() => vi.advanceTimersByTime(4000));
  expect(waiting()).toMatch(/server is waking up.*already write and send/);

  fireEvent.click(button("Use an example"));
  fireEvent.click(button("Send"));
  expect(waiting()).toBe("Reading your answer...");
  act(() => vi.advanceTimersByTime(4000));
  expect(waiting()).toBe(`The server is waking up, which can take a minute.${IN_DANGER}`);
});

test("a slow reply does not blame a server that has answered", async () => {
  fakeServer({ "POST /entries": () => new Promise(() => {}) });
  render(<App />);
  await screen.findByLabelText(QUESTION.text);
  vi.useFakeTimers();
  fireEvent.change(screen.getByLabelText(QUESTION.text), { target: { value: "Something happened." } });
  fireEvent.click(button("Send"));
  act(() => vi.advanceTimersByTime(4000));
  expect(waiting()).toBe(`Still working on the reply.${IN_DANGER}`);
});

const waiting = () => {
  const ask = screen.getByRole("region", { name: "Question and reply" });
  return ask.querySelector(".waiting")!.textContent;
};

const crisisLine = () => document.querySelector(".crisis-line")!;

const ASKED_BACK = ENTRY.analysis.follow_up_question;

// a guest with an AI model behind the replies, who has just had one that ends with a question
async function askedBack() {
  const server = guestWithAMap();
  server.people.get("guest")!.provider = "anthropic";
  render(<App />);
  await answer("I put off the landlord call again.");
  const box = await screen.findByLabelText<HTMLTextAreaElement>(ASKED_BACK);
  // until the Map has been read again, so that the next request is the one a test sends
  await waitFor(() => expect(button("Next question").disabled).toBe(false));
  return { ...server, box };
}

const button = (name: string) => screen.getByRole<HTMLButtonElement>("button", { name });

async function followUp(text: string) {
  fireEvent.change(await screen.findByLabelText(ASKED_BACK), { target: { value: text } });
  await waitFor(() => expect(button("Send").disabled).toBe(false));
  fireEvent.click(button("Send"));
}

test("the question asked back has a box of its own, next to the next question", async () => {
  const { box, body } = await askedBack();
  expect(box.value).toBe("");
  expect(box.maxLength).toBe(5000);

  // what was sent comes first, then the reply, then the box and right under it the crisis lines
  const parts = [
    screen.getByText(/landlord call again/),
    screen.getByText(ENTRY.analysis.reflection),
    box,
    crisisLine(),
  ];
  for (const [n, part] of parts.slice(1).entries()) {
    expect(parts[n].compareDocumentPosition(part)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  }
  expect(screen.queryByRole("button", { name: /recorded reply/ })).toBeNull();

  await followUp("I turned the phone over.");
  expect(await screen.findByText("I turned the phone over.", { selector: "blockquote" })).toBeTruthy();
  // over the answer that was sent, and over the box for the next one
  expect(screen.getAllByText(ASKED_BACK)).toHaveLength(2);
  expect(body("POST /entries")).toEqual({ follow_up_to: "e2", response: "I turned the phone over." });
});

test("the next question asks before it drops what is in the box", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const { box } = await askedBack();
  fireEvent.change(box, { target: { value: "I turned the phone over." } });
  fireEvent.click(button("Next question"));
  expect(confirm).toHaveBeenCalledOnce();
  expect(box.value).toBe("I turned the phone over.");

  confirm.mockReturnValue(true);
  fireEvent.click(button("Next question"));
  expect(await screen.findByLabelText(QUESTION.text)).toHaveProperty("value", "");
  confirm.mockRestore();
});

test("nothing can be typed while an answer is on its way", async () => {
  let reply = (_: Response) => {};
  const waiting = new Promise<Response>((resolve) => (reply = resolve));
  fakeServer({ "POST /entries": () => waiting });
  render(<App />);
  await answer("I put off the landlord call again.");
  const box = screen.getByLabelText(QUESTION.text);
  expect(box).toHaveProperty("readOnly", true);
  reply(Response.json(ENTRY, { status: 201 }));
  await screen.findByText(ENTRY.analysis.reflection);
});

test("a returning guest can type while the Map still loads", async () => {
  const server = guestWithAMap({ "GET /map": () => new Promise<Response>(() => {}) });
  server.people.get("guest")!.provider = "anthropic";
  render(<App />);
  expect(await screen.findByLabelText(QUESTION.text)).toHaveProperty("readOnly", false);
});

test("after two follow-ups in a row only the next question is left", async () => {
  const { body } = await askedBack();
  await followUp("one");
  await screen.findByText("one", { selector: "blockquote" });
  await followUp("two");
  await screen.findByText("two", { selector: "blockquote" });
  expect(body("POST /entries")).toEqual({ follow_up_to: "e3", response: "two" });
  expect(screen.queryByRole("textbox", { name: ASKED_BACK })).toBeNull();
  expect(screen.queryByRole("button", { name: "Send" })).toBeNull();

  await waitFor(() => expect(button("Next question").disabled).toBe(false));
  fireEvent.click(button("Next question"));
  await answer("Something else.");
  expect(await screen.findByLabelText(ASKED_BACK)).toBeTruthy();
});

test("the keyword program's question is not shown, because nobody can answer it", async () => {
  fakeServer();
  render(<App />);
  await answer("I put off the landlord call again.");
  await screen.findByText(ENTRY.analysis.reflection);
  expect(screen.queryByText(ASKED_BACK)).toBeNull();
  expect(button("Next question")).toBeTruthy();
});

test("the box says when a follow-up is on its way", async () => {
  const { fetch } = await askedBack();
  let arrive = (_: Response) => {};
  fetch.mockImplementationOnce(() => new Promise((resolve) => (arrive = resolve)));
  await followUp("I turned the phone over.");
  expect(waiting()).toBe("Reading your answer...");
  expect(button("Sending...").disabled).toBe(true);
  expect(button("Next question").disabled).toBe(true);
  await act(async () => arrive(refuse(502, "provider_error")));
});

test.each([
  [502, "provider_error", /analysis failed.*not saved/],
  [429, "daily_limit_reached", /not saved.*tomorrow/],
  [503, "service_unavailable", /busy.*still in the box/],
  [404, "not_found", /can no longer be answered.*not saved/],
  [409, "answers_deleted", /were deleted.*not saved.*send it again/],
])("a follow-up that fails stays in its box: %s %s", async (status, error, message) => {
  const { fetch, box } = await askedBack();
  fetch.mockImplementationOnce(async () => refuse(status, error));
  await followUp("I turned the phone over.");
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toMatch(message);
  expect(alert.textContent).toMatch(/call 911 .* text 988/);
  expect(box.value).toBe("I turned the phone over.");
  expect(screen.getByText(ENTRY.analysis.reflection)).toBeTruthy();
});

test("a flagged follow-up shows the fixed reply and asks nothing back", async () => {
  const { fetch } = await askedBack();
  fetch.mockImplementationOnce(async () => Response.json(FLAGGED, { status: 201 }));
  await followUp("I have been thinking about killing myself.");
  expect(await screen.findByText(reads("If you are in danger now, call 911."))).toBeTruthy();
  expect(screen.queryByText("I have been thinking about killing myself.")).toBeNull();
  expect(screen.queryByText(ENTRY.analysis.reflection)).toBeNull();
  expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
  expect(button("Next question")).toBeTruthy();
});

test("a flagged follow-up that cannot be stored shows the crisis lines next to the reply before it", async () => {
  const { fetch, box } = await askedBack();
  const { emergency, resources_intro, resources } = FLAGGED;
  const lines = { emergency, resources_intro, resources };
  fetch.mockImplementationOnce(async () => refuse(500, "not_stored", lines));
  await followUp("I have been thinking about killing myself.");
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("988 Lifeline: call or text 988");
  expect(box.value).toBe("I have been thinking about killing myself.");
});
