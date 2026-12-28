import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { ENTRY, QUESTION, fakeServer, fillInBrowser, listed, reads, refuse } from "./fakeServer";
import { IN_DANGER } from "./Notice";

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

// an account with these answers, newest first
async function show(entries: object[], more = {}) {
  const server = fakeServer({ "GET /entries": () => Response.json(entries), ...more });
  server.remember({ token: "t", username: "kart" });
  server.people.get("t")!.answers = entries.length;
  render(<App />);
  const list = within(await screen.findByRole("region", { name: "Your answers" }));
  await waitFor(() => expect(list.queryAllByRole("group")).not.toHaveLength(0));
  return { ...server, list };
}

const rows = () =>
  screen.getByRole("region", { name: "Your answers" }).querySelectorAll<HTMLDetailsElement>(":scope > details");

async function open(index: number) {
  rows()[index].open = true;
  fireEvent(rows()[index], new Event("toggle"));
  await waitFor(() => expect(rows()[index].querySelector("blockquote")).toBeTruthy());
  return within(rows()[index]);
}

test("nobody without answers has the list", async () => {
  fakeServer();
  render(<App />);
  await screen.findByText(/^Nothing is stored about you/);
  expect(screen.queryByRole("region", { name: "Your answers" })).toBeNull();
});

test("an answer shows its question and themes, and opens to all of it", async () => {
  await show([listed(1)]);
  const summary = rows()[0].querySelector("summary")!;
  expect(summary.textContent).toContain("Dec 1");
  expect(summary.textContent).toContain(QUESTION.text);
  expect(summary.textContent).toContain("Putting off a task");
  expect(screen.queryByText("Answer number 1.")).toBeNull();
  const row = await open(0);
  expect(row.getByText("Answer number 1.")).toBeTruthy();
  expect(row.getByText(ENTRY.analysis.reflection)).toBeTruthy();
});

test("ten show at first, and the rest after a click", async () => {
  await show(Array.from({ length: 23 }, (_, n) => listed(23 - n)));
  expect(rows()).toHaveLength(10);
  fireEvent.click(screen.getByRole("button", { name: "Show more" }));
  expect(rows()).toHaveLength(20);
  fireEvent.click(screen.getByRole("button", { name: "Show more" }));
  expect(rows()).toHaveLength(23);
  expect(screen.queryByRole("button", { name: "Show more" })).toBeNull();
});

test("a flagged answer shows its text and the crisis lines, and no label", async () => {
  await show([listed(1, { analysis: null })]);
  const row = await open(0);
  expect(row.getByText("Answer number 1.")).toBeTruthy();
  expect(row.getByText(reads(`This answer got no reflection. ${IN_DANGER}`))).toBeTruthy();
  expect(row.queryByText(/flag|risk|danger check/i)).toBeNull();
  expect(row.queryByRole("alert")).toBeNull();
});

test("deleting asks once, and takes the follow-ups along", async () => {
  const entries = [
    listed(3),
    listed(2, { follow_up_to: "e1", question_text: "And then?" }),
    listed(1),
  ];
  const server = await show(entries);
  const row = await open(2);
  fireEvent.click(row.getByRole("button", { name: "Delete this answer" }));
  expect(row.getByText(/2 answers, with the replies.*cannot be undone/)).toBeTruthy();
  expect(document.activeElement?.textContent).toBe("Keep it");
  fireEvent.click(row.getByRole("button", { name: "Keep it" }));
  expect(server.log().filter((line) => line.startsWith("DELETE"))).toEqual([]);

  fireEvent.click(row.getByRole("button", { name: "Delete this answer" }));
  const before = server.log().filter((line) => line === "GET /map t").length;
  fireEvent.click(row.getByRole("button", { name: "Delete for good" }));
  await waitFor(() => expect(rows()).toHaveLength(1));
  expect(screen.getByText("2 answers are deleted.")).toBeTruthy();
  expect(document.activeElement?.textContent).toBe("Your answers");
  expect(server.log()).toContain("DELETE /entries/e1 t");
  await waitFor(() =>
    expect(server.log().filter((line) => line === "GET /map t")).toHaveLength(before + 1),
  );
});

test("a delete that fails says so and keeps the answer", async () => {
  await show([listed(1)], { "DELETE /entries/e1": () => refuse(500, "") });
  const row = await open(0);
  fireEvent.click(row.getByRole("button", { name: "Delete this answer" }));
  fireEvent.click(row.getByRole("button", { name: "Delete for good" }));
  expect(await screen.findByText(/went wrong on the server/)).toBeTruthy();
  expect(rows()).toHaveLength(1);
});

test("a reply goes with its answer, and the page asks the next question", async () => {
  fakeServer();
  render(<App />);
  fireEvent.change(await screen.findByLabelText(QUESTION.text), { target: { value: "A call." } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByText(ENTRY.analysis.reflection);
  await waitFor(() => expect(rows()).toHaveLength(1));
  const row = await open(0);
  fireEvent.click(row.getByRole("button", { name: "Delete this answer" }));
  await waitFor(() => fireEvent.click(row.getByRole("button", { name: "Delete for good" })));
  expect(await screen.findByLabelText(QUESTION.text)).toBeTruthy();
  await waitFor(() => expect(screen.queryByRole("region", { name: "Your answers" })).toBeNull());
  expect(screen.queryByText(ENTRY.analysis.reflection)).toBeNull();
  expect(document.activeElement).toBe(screen.getByRole("region", { name: "Question and reply" }));
});

test("signing out clears the page at once, also when the server is slow", async () => {
  await show([listed(1)], { "DELETE /sessions": () => new Promise(() => {}) });
  await open(0);
  const feedback = () => screen.getByLabelText<HTMLTextAreaElement>(/^What confused you/);
  fireEvent.change(feedback(), { target: { value: "a private note" } });
  fireEvent.click(screen.getByRole("button", { name: "Signed in as kart" }));
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  await waitFor(() => expect(screen.queryByText("Answer number 1.")).toBeNull());
  expect(localStorage.getItem("depthmap-session")).toBeNull();
  await waitFor(() => expect(feedback().value).toBe(""));
});

test("deleted answers leave the page also when no next question comes", async () => {
  let down = false;
  await show([listed(1)], {
    "GET /questions/next": () => (down ? refuse(503, "service_unavailable") : Response.json(QUESTION)),
  });
  await open(0);
  down = true;
  fireEvent.click(screen.getByRole("button", { name: "Delete my answers" }));
  fireEvent.click(screen.getByRole("button", { name: "Delete for good" }));
  await waitFor(() => expect(screen.queryByText("Answer number 1.")).toBeNull());
});

test("keeping an answer puts the focus back on its delete button", async () => {
  await show([listed(1)]);
  const row = await open(0);
  fireEvent.click(row.getByRole("button", { name: "Delete this answer" }));
  fireEvent.click(row.getByRole("button", { name: "Keep it" }));
  expect(document.activeElement).toBe(row.getByRole("button", { name: "Delete this answer" }));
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
  const box = () => document.querySelector<HTMLTextAreaElement>("#answer")!;
  fireEvent.change(box(), { target: { value: "An answer." } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByRole("button", { name: "Next question" });
  const row = await open(0);
  fireEvent.click(row.getByRole("button", { name: "Delete this answer" }));
  fireEvent.click(row.getByRole("button", { name: "Delete for good" }));
  fireEvent.click(screen.getByRole("button", { name: "Next question" }));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Skip this question" })).toBeTruthy());
  fireEvent.change(box(), { target: { value: "a new draft" } });
  finish();
  await screen.findByText("The answer is deleted.");
  expect(box().value).toBe("a new draft");
});

test("a change to the Map is not sent as the person who signs in next", async () => {
  const finish: (() => void)[] = [];
  const server = await show([listed(1)], {
    "POST /map/actions": () =>
      new Promise((done) => finish.push(() => done(Response.json({}, { status: 201 })))),
  });
  const sent = () => server.log().filter((line) => line.startsWith("POST /map/actions")).length;
  fireEvent.click(await screen.findByRole("button", { name: /^Putting off a task, 1 answer/ }));
  const marks = within(screen.getByRole("group", { name: "What it did for you on Dec 1" }));
  fireEvent.click(marks.getByRole("button", { name: "Helped" }));
  fireEvent.click(marks.getByRole("button", { name: "Got in the way" }));
  await waitFor(() => expect(sent()).toBe(1));
  fireEvent.click(screen.getByRole("button", { name: "Signed in as kart" }));
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  localStorage.setItem("depthmap-session", JSON.stringify({ token: "other", username: "other" }));
  finish[0]();
  await new Promise((done) => setTimeout(done, 50));
  expect(sent()).toBe(1);
});
