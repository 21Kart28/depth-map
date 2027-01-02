import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { IN_DANGER } from "./crisis";
import { ENTRY, QUESTION, fakeServer, fillInBrowser, listed, reads, refuse } from "./fakeServer";

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const rows = () => [...document.querySelectorAll<HTMLAnchorElement>(".list li > a")];
const goTo = (name: string) =>
  fireEvent.click(screen.getByRole("link", { name: new RegExp(`^${name}`) }));
const opened = () => within(screen.getByRole("article", { name: "Open answer" }));

// an account with these answers, newest first, on the screen that lists them
async function show(entries: object[], more = {}) {
  const server = fakeServer({ "GET /entries": () => Response.json(entries), ...more });
  server.remember({ token: "t", username: "kart" });
  server.people.get("t")!.answers = entries.length;
  history.replaceState(null, "", "/#answers");
  render(<App />);
  await waitFor(() => expect(rows()).toHaveLength(entries.length));
  return server;
}

async function open(index: number) {
  const { id } = rows()[index];
  fireEvent.click(rows()[index]);
  await waitFor(() => expect(location.hash).toBe(id.replace("answer-", "#answers/")));
  await waitFor(() => expect(document.activeElement?.tagName).toBe("H2"));
  return opened();
}

test("without answers the screen says what comes here and leads to the question", async () => {
  fakeServer().remember({ token: "t", username: "kart" });
  history.replaceState(null, "", "/#answers");
  const { people } = fakeServer();
  people.set("t", { username: "kart", answers: 0 });
  render(<App />);
  const link = await screen.findByRole("link", { name: "Answer a question" });
  expect(link.getAttribute("href")).toBe("#today");
});

test("a row leads with what the person wrote, then the date and the themes", async () => {
  await show([listed(1)]);
  const [text, rest] = rows()[0].children;
  expect(text.textContent).toBe("Answer number 1.");
  expect(rest.textContent).toBe("Dec 1, Putting things off");
  expect(rows()[0].textContent).not.toContain(QUESTION.text);
});

test("an open answer has the question, all of the text and the reply", async () => {
  const long = "I waited for the bus. ".repeat(20).trim();
  await show([listed(2), listed(1, { response: long })]);
  const answer = await open(1);
  expect(rows()[1].getAttribute("aria-current")).toBe("true");
  expect(answer.getByText("Tuesday, December 1, 2026")).toBe(document.activeElement);
  expect(answer.getByText(QUESTION.text)).toBeTruthy();
  expect(answer.getByText(long)).toBeTruthy();
  expect(answer.getByText(ENTRY.analysis.reflection)).toBeTruthy();
  expect(answer.getByText("Themes: Putting things off")).toBeTruthy();
});

test("going back to the list puts the focus where it was", async () => {
  await show([listed(2), listed(1)]);
  await open(1);
  fireEvent.click(screen.getByRole("link", { name: "All answers" }));
  await waitFor(() => expect(document.activeElement).toBe(rows()[1]));
});

test("the newest answer with a reply is open at first, and not one that may be about danger", async () => {
  await show([listed(2, { analysis: null }), listed(1)]);
  expect(opened().getByText("Answer number 1.")).toBeTruthy();
});

test("the list says since when, or how many more there are than it shows", async () => {
  await show([listed(2), listed(1)]);
  expect(screen.getByText("2 answers since Dec 1, 2026")).toBeTruthy();
});

test("past a hundred the list says where the rest is", async () => {
  const server = fakeServer({ "GET /entries": () => Response.json([listed(1)]) });
  server.remember({ token: "t", username: "kart" });
  server.people.get("t")!.answers = 120;
  history.replaceState(null, "", "/#answers");
  render(<App />);
  expect(await screen.findByText(/These are the newest 100.*has all 120/)).toBeTruthy();
});

test("a flagged answer shows its text and the crisis lines, and no label", async () => {
  await show([listed(1, { analysis: null })]);
  const answer = await open(0);
  expect(answer.getByText("Answer number 1.")).toBeTruthy();
  expect(answer.getByText(reads(`This answer got no reflection. ${IN_DANGER}`))).toBeTruthy();
  expect(answer.queryByText(/flag|risk|danger check/i)).toBeNull();
  expect(answer.queryByRole("alert")).toBeNull();
});

test("deleting asks once, and takes the follow-ups along", async () => {
  const entries = [
    listed(3),
    listed(2, { follow_up_to: "e1", question_text: "And then?" }),
    listed(1),
  ];
  const server = await show(entries);
  const answer = await open(2);
  fireEvent.click(answer.getByRole("button", { name: "Delete this answer" }));
  expect(answer.getByText(/2 answers, with the replies.*cannot be undone/)).toBeTruthy();
  expect(document.activeElement?.textContent).toBe("Keep it");
  fireEvent.click(answer.getByRole("button", { name: "Keep it" }));
  expect(server.log().filter((line) => line.startsWith("DELETE"))).toEqual([]);

  fireEvent.click(answer.getByRole("button", { name: "Delete this answer" }));
  const before = server.log().filter((line) => line === "GET /map t").length;
  fireEvent.click(answer.getByRole("button", { name: "Delete for good" }));
  await waitFor(() => expect(rows()).toHaveLength(1));
  expect(screen.getByText("2 answers are deleted.")).toBeTruthy();
  expect(document.activeElement).toBe(screen.getByRole("heading", { level: 1, name: "Answers" }));
  // the address of an answer that is gone is not kept
  await waitFor(() => expect(location.hash).toBe("#answers"));
  expect(server.log()).toContain("DELETE /entries/e1 t");
  await waitFor(() =>
    expect(server.log().filter((line) => line === "GET /map t")).toHaveLength(before + 1),
  );
});

test("a delete that fails says so and keeps the answer", async () => {
  await show([listed(1)], { "DELETE /entries/e1": () => refuse(500, "") });
  const answer = await open(0);
  fireEvent.click(answer.getByRole("button", { name: "Delete this answer" }));
  fireEvent.click(answer.getByRole("button", { name: "Delete for good" }));
  expect(await screen.findByText(/went wrong on the server/)).toBeTruthy();
  expect(rows()).toHaveLength(1);
});

test("keeping an answer puts the focus back on its delete button", async () => {
  await show([listed(1)]);
  const answer = await open(0);
  fireEvent.click(answer.getByRole("button", { name: "Delete this answer" }));
  fireEvent.click(answer.getByRole("button", { name: "Keep it" }));
  expect(document.activeElement).toBe(answer.getByRole("button", { name: "Delete this answer" }));
});

const box = () => document.querySelector<HTMLTextAreaElement>("#answer")!;

test("a reply goes with its answer, and the page asks the next question", async () => {
  fakeServer().remember({ token: "t", username: "kart" });
  render(<App />);
  await screen.findByRole("link", { name: "Answers 1" });
  fireEvent.change(await screen.findByLabelText(QUESTION.text), { target: { value: "A call." } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByText(ENTRY.analysis.reflection);
  await screen.findByRole("link", { name: "Answers 2" });
  goTo("Answers");
  await waitFor(() => expect(rows()).toHaveLength(2));
  const answer = await open(0);
  fireEvent.click(answer.getByRole("button", { name: "Delete this answer" }));
  fireEvent.click(answer.getByRole("button", { name: "Delete for good" }));
  await screen.findByRole("link", { name: "Answers 1" });
  goTo("Today");
  expect(await screen.findByLabelText(QUESTION.text)).toBeTruthy();
  expect(screen.queryByText(ENTRY.analysis.reflection)).toBeNull();
});

test("a slow delete does not empty the box of the next question", async () => {
  let finish = () => {};
  await show([listed(2), listed(1)], {
    "POST /entries": () => Response.json({ ...ENTRY, id: "e2" }, { status: 201 }),
    "DELETE /entries/e2": () =>
      new Promise((done) => {
        finish = () => done(new Response(null, { status: 204 }));
      }),
  });
  goTo("Today");
  await waitFor(() => expect(box()).toBeTruthy());
  fireEvent.change(box(), { target: { value: "An answer." } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByRole("button", { name: "Next question" });
  goTo("Answers");
  await waitFor(() => expect(rows()).toHaveLength(2));
  const answer = await open(0);
  fireEvent.click(answer.getByRole("button", { name: "Delete this answer" }));
  fireEvent.click(answer.getByRole("button", { name: "Delete for good" }));
  goTo("Today");
  fireEvent.click(await screen.findByRole("button", { name: "Next question" }));
  await screen.findByRole("button", { name: "Skip" });
  fireEvent.change(box(), { target: { value: "a new draft" } });
  finish();
  await new Promise((done) => setTimeout(done, 50));
  expect(box().value).toBe("a new draft");
});

test("deleted answers leave the page also when no next question comes", async () => {
  let down = false;
  await show([listed(1)], {
    "GET /questions/next": () => (down ? refuse(503, "service_unavailable") : Response.json(QUESTION)),
  });
  down = true;
  goTo("Settings");
  fireEvent.click(await screen.findByRole("button", { name: "Delete my answers" }));
  fireEvent.click(screen.getByRole("button", { name: "Delete for good" }));
  await screen.findByText("Your answers are deleted.");
  goTo("Answers");
  await screen.findByRole("heading", { level: 1, name: "Answers" });
  expect(screen.queryByText("Answer number 1.")).toBeNull();
});

test("signing out clears the page at once, also when the server is slow", async () => {
  await show([listed(1)], { "DELETE /sessions": () => new Promise(() => {}) });
  goTo("Settings");
  const feedback = await screen.findByLabelText(/^What confused you/);
  fireEvent.change(feedback, { target: { value: "a private note" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(localStorage.getItem("depthmap-session")).toBeNull();
  expect(screen.queryByDisplayValue("a private note")).toBeNull();

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Sign in");
  expect(screen.queryByText("Answer number 1.")).toBeNull();
});
