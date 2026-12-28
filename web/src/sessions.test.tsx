import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { ENTRY, FLAGGED, QUESTION, fakeServer, reads, refuse } from "./fakeServer";
import { IN_DANGER } from "./Notice";
import { savedSession } from "./session";

const TEXT = "I put off the landlord call again.";
const PASSWORD = "correct horse battery";

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
});

const box = () => screen.findByLabelText<HTMLTextAreaElement>(QUESTION.text);
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

async function send(text = TEXT) {
  fireEvent.change(await box(), { target: { value: text } });
  press("Send");
}

// the forms are read as a browser would fill them in: straight into the fields
async function fill(section: string, name: string, password: string) {
  const form = within(await screen.findByRole("region", { name: section }));
  const fields = [form.getAllByLabelText("Name"), form.getAllByLabelText("Password")];
  return (index: number) => {
    fireEvent.change(fields[0][index], { target: { value: name } });
    fireEvent.change(fields[1][index], { target: { value: password } });
    fireEvent.submit(fields[0][index].closest("form")!);
  };
}

const crisisLines = () => {
  const ask = within(screen.getByRole("region", { name: "Question and reply" }));
  return ask.getAllByText(reads(IN_DANGER))[0];
};

const firstVisit = async () => {
  await screen.findByText(/^Nothing is stored about you/);
  expect(screen.getByText("Example with made-up answers")).toBeTruthy();
  expect((await box()).value).toBe("");
};

test("a visit stores nothing and drops the id of older versions", async () => {
  localStorage.setItem("depthmap-client-id", "old");
  const server = fakeServer();
  render(<App />);
  await firstVisit();
  expect(server.log().filter((line) => !line.startsWith("GET"))).toEqual([]);
  expect(localStorage.length).toBe(0);
});

test("the first answer makes a guest, and the second one uses it", async () => {
  const server = fakeServer();
  render(<App />);
  await send();
  await screen.findByText(ENTRY.analysis.reflection);
  expect(server.log().filter((line) => line.startsWith("POST"))).toEqual([
    "POST /guests",
    "POST /entries token-1",
  ]);
  expect(await screen.findByText(/^1 answer stored/)).toBeTruthy();

  press("Next question");
  await send();
  await screen.findByText(ENTRY.analysis.reflection);
  expect(server.log().filter((line) => line === "POST /guests")).toHaveLength(1);
  expect(server.log()).toContain("GET /questions/next token-1");
});

test("a guest the server forgot becomes a new one, and the answer is sent again once", async () => {
  const server = fakeServer();
  server.remember({ token: "old", username: null });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  server.people.delete("old");
  await send();

  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  expect(server.log().filter((line) => line.startsWith("POST"))).toEqual([
    "POST /entries old",
    "POST /guests",
    "POST /entries token-1",
  ]);
});

test("a second refusal is not tried again, and the answer stays in the box", async () => {
  const server = fakeServer({ "POST /entries": () => refuse(401, "not_signed_in") });
  render(<App />);
  await send();
  expect((await screen.findByRole("alert")).textContent).toMatch(/no longer knows this browser/);
  expect(server.log().filter((line) => line.startsWith("POST /entries"))).toHaveLength(2);
  expect((await box()).value).toBe(TEXT);
});

test("an account that is signed out signs in again and keeps what was typed", async () => {
  const server = fakeServer();
  server.remember({ token: "old", username: "kart" });
  render(<App />);
  await screen.findByText("kart");
  server.people.delete("old");
  await send();

  expect((await screen.findByRole("alert")).textContent).toMatch(/signed out.*still in the box/);
  expect(crisisLines()).toBeTruthy();
  expect((await box()).value).toBe(TEXT);
  expect(server.log()).not.toContain("POST /guests");

  (await fill("Sign in again", "kart", PASSWORD))(0);
  await waitFor(() => expect(screen.queryByText("Your sign-in has ended")).toBeNull());
  expect(crisisLines()).toBeTruthy();
  expect((await box()).value).toBe(TEXT);
  await waitFor(() => press("Send"));
  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  expect(server.log()).toContain("POST /entries token-1");
});

test("a sign-in that ended is noticed when the page opens, also the next time", async () => {
  const server = fakeServer();
  server.remember({ token: "old", username: "kart" }, false);
  const { unmount } = render(<App />);
  expect(await screen.findByText("Your sign-in has ended")).toBeTruthy();
  unmount();
  render(<App />);
  expect(await screen.findByText("Your sign-in has ended")).toBeTruthy();
  expect(await box()).toBeTruthy();
  expect(savedSession()).toEqual({ token: null, username: "kart" });
});

test("someone who cannot sign in goes on as a guest with the same answer", async () => {
  const server = fakeServer();
  server.remember({ token: "old", username: "kart" }, false);
  render(<App />);
  await screen.findByText("Your sign-in has ended");
  await send();
  await screen.findByRole("alert");
  press("Go on without the account");
  expect((await box()).value).toBe(TEXT);
  press("Send");
  expect(await screen.findByText(ENTRY.analysis.reflection)).toBeTruthy();
  expect(server.log().slice(-4)).toContain("POST /entries token-1");
});

// someone with an AI model behind the replies, who has typed an answer to the question asked back
async function askedBack(username: string | null) {
  const server = fakeServer();
  server.remember({ token: "old", username });
  server.people.get("old")!.provider = "anthropic";
  render(<App />);
  await send();
  const box = await screen.findByLabelText<HTMLTextAreaElement>(ENTRY.analysis.follow_up_question);
  fireEvent.change(box, { target: { value: "I turned the phone over." } });
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Send" });
  await waitFor(() => expect(button.disabled).toBe(false));
  server.people.delete("old");
  press("Send");
  return { ...server, box };
}

test("a follow-up waits in its box until the same account is signed in again", async () => {
  const server = await askedBack("kart");
  expect((await screen.findByRole("alert")).textContent).toMatch(/signed out.*still in the box/);
  (await fill("Sign in again", "kart", PASSWORD))(0);
  await waitFor(() => expect(screen.queryByText("Your sign-in has ended")).toBeNull());
  expect(server.box.value).toBe("I turned the phone over.");
  await waitFor(() => press("Send"));
  await waitFor(() => expect(server.log()).toContain("POST /entries token-1"));
  expect(server.body("POST /entries")).toEqual({
    follow_up_to: "e2",
    response: "I turned the phone over.",
  });
});

test("another account does not get to see or answer the question asked back", async () => {
  const server = await askedBack("kart");
  await screen.findByText("Your sign-in has ended");
  (await fill("Sign in again", "other", PASSWORD))(0);
  expect((await box()).value).toBe("");
  expect(screen.queryByText(ENTRY.analysis.reflection)).toBeNull();
  expect(server.log()).not.toContain("POST /entries token-1");
});

test("a follow-up is not sent as a new guest, who has no such entry", async () => {
  const server = await askedBack(null);
  expect((await screen.findByRole("alert")).textContent).toMatch(/can no longer be answered/);
  expect(server.box.value).toBe("I turned the phone over.");
  expect(server.log()).not.toContain("POST /guests");
});

// what the API adds to every error when the phrase lists flag the answer
const LINES = {
  emergency: FLAGGED.emergency,
  resources_intro: FLAGGED.resources_intro,
  resources: FLAGGED.resources,
};

test("a flagged answer shows the crisis lines when the sign-in has ended", async () => {
  const server = fakeServer({ "POST /entries": () => refuse(401, "not_signed_in", LINES) });
  server.remember({ token: "old", username: "kart" }, false);
  render(<App />);
  await screen.findByText("Your sign-in has ended");
  await send();
  expect(await screen.findByText(reads(FLAGGED.emergency))).toBeTruthy();
  expect(screen.getByText(reads("988 Lifeline: call or text 988"), { selector: "li" })).toBeTruthy();
  expect((await box()).value).toBe(TEXT);
});

test("a flagged answer shows the crisis lines when no guest can be made", async () => {
  fakeServer({
    "POST /guests": () => new Response("", { status: 500 }),
    "POST /entries": () => refuse(401, "not_signed_in", LINES),
  });
  render(<App />);
  await send();
  expect(await screen.findByText(reads(FLAGGED.emergency))).toBeTruthy();
  const alert = screen.getByRole("alert");
  await waitFor(() => expect(alert.textContent).toMatch(/went wrong on the server/));
  expect(alert.textContent).toContain("988 Lifeline: call or text 988");
  expect((await box()).value).toBe(TEXT);
});

test("the crisis lines show only when the second try fails too", async () => {
  let arrive = (_: Response) => {};
  const slow = new Promise<Response>((resolve) => (arrive = resolve));
  const server = fakeServer({
    "POST /entries": () => refuse(401, "not_signed_in", LINES),
    "POST /guests": () => slow,
  });
  server.remember({ token: "guest", username: null });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  await send();
  await waitFor(() => expect(server.log()).toContain("POST /guests"));
  expect(screen.queryByRole("alert")).toBeNull();
  await act(async () => arrive(refuse(503, "service_unavailable")));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(FLAGGED.emergency);
  expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts).toContain(alert);
  // the panel has these numbers, so the page's own line is not said again beside it
  expect(screen.queryByText(reads(IN_DANGER))).toBeNull();
});

test("nothing can be deleted while an answer is on its way", async () => {
  let arrive = (_: Response) => {};
  const slow = new Promise<Response>((resolve) => (arrive = resolve));
  fakeServer({ "POST /entries": () => slow }).remember({ token: "guest", username: null });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  await send();
  const button = screen.getByRole("button", { name: "Delete everything" });
  await waitFor(() => expect(button.matches(":disabled")).toBe(true));
  arrive(Response.json(ENTRY, { status: 201 }));
  await waitFor(() => expect(button.matches(":disabled")).toBe(false));
});

test("a guest makes an account and keeps the answers and the Map", async () => {
  const server = fakeServer();
  server.remember({ token: "guest", username: null });
  render(<App />);
  expect(await screen.findByText(/moves into it: 1 answer/)).toBeTruthy();
  (await fill("Account", "kart", PASSWORD))(0);

  expect(await screen.findByText("kart")).toBeTruthy();
  expect(server.log()).toContain("POST /accounts guest");
  expect(server.body("POST /accounts")).toEqual({ username: "kart", password: PASSWORD });
  expect(savedSession()).toEqual({ token: "token-1", username: "kart" });
  expect(screen.getByRole("button", { name: /^Putting off a task, 1 answer/ })).toBeTruthy();
  expect(document.activeElement?.textContent).toBe("Account");
});

test("the forms work with password managers, and say there is no reset", async () => {
  fakeServer();
  render(<App />);
  const account = within(await screen.findByRole("region", { name: "Account" }));
  const attribute = (label: string) =>
    account.getAllByLabelText(label).map((field) => field.getAttribute("autocomplete"));
  expect(attribute("Name")).toEqual(["username", "username"]);
  expect(attribute("Password")).toEqual(["new-password", "current-password"]);
  expect(account.getByText(/never asks for your email, so there is no password reset/)).toBeTruthy();
  expect(account.getByLabelText("Invite code").closest("details")!.open).toBe(false);
});

async function sendCode(code: string) {
  fireEvent.change(await screen.findByLabelText("Invite code"), { target: { value: code } });
  fireEvent.submit(screen.getByLabelText("Invite code").closest("form")!);
}

test("an invite code works without an account, and the page then says who reads the answers", async () => {
  const server = fakeServer();
  render(<App />);
  await sendCode("abc");
  expect(await screen.findByText(/Your answer is sent to Anthropic/)).toBeTruthy();
  expect(screen.getByText("An AI model writes the replies to your answers.")).toBeTruthy();
  expect(screen.queryByLabelText("Invite code")).toBeNull();
  expect(document.activeElement?.textContent).toBe("Account");
  expect(server.log()).toContain("POST /me/invite token-1");
  expect(server.body("POST /me/invite")).toEqual({ invite_code: "abc" });
});

test("where everyone gets the AI model, nobody is asked for a code", async () => {
  fakeServer({ "GET /health": () => Response.json({ provider: "anthropic" }) });
  render(<App />);
  expect(await screen.findByText(/Your answer is sent to Anthropic/)).toBeTruthy();
  expect(await screen.findByText("Make an account")).toBeTruthy();
  expect(screen.queryByLabelText("Invite code")).toBeNull();
});

test("a guest who has answered stays the same guest with a code", async () => {
  const server = fakeServer();
  render(<App />);
  await send();
  await screen.findByText(ENTRY.analysis.reflection);
  await sendCode("abc");
  await screen.findByText(/Your answer is sent to Anthropic/);
  expect(server.log().filter((line) => line.startsWith("POST /guests"))).toHaveLength(1);
});

test("a wrong code is explained and stays in the box, and the new guest can be deleted", async () => {
  fakeServer({ "POST /me/invite": () => refuse(403, "wrong_invite_code") });
  render(<App />);
  await sendCode("abc");
  expect((await screen.findByRole("alert")).textContent).toBe("That invite code is not right.");
  expect(await screen.findByText(/^0 answers stored/)).toBeTruthy();
  expect(screen.getByDisplayValue("abc")).toBeTruthy();
});

test("an answer and a code sent at the same moment belong to one guest", async () => {
  const server = fakeServer();
  // slow enough for the second request to start before the first guest is there
  const answer = server.fetch.getMockImplementation()!;
  server.fetch.mockImplementation(async (url, init) => {
    await new Promise((resolve) => setTimeout(resolve, 20));
    return answer(url, init);
  });
  render(<App />);
  fireEvent.change(await box(), { target: { value: TEXT } });
  await sendCode("abc");
  press("Send");
  await screen.findByText(ENTRY.analysis.reflection);
  await screen.findByText(/Your answer is sent to Anthropic/);
  const sent = server.log().filter((line) => line.startsWith("POST"));
  expect(sent.filter((line) => line === "POST /guests")).toHaveLength(1);
  expect(sent).toContain("POST /entries token-1");
  expect(sent).toContain("POST /me/invite token-1");
});

test("a code from a guest the server no longer knows works at the second try", async () => {
  const server = fakeServer();
  server.remember({ token: "gone", username: null });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  server.people.delete("gone");
  await sendCode("abc");
  expect((await screen.findByRole("alert")).textContent).toMatch(/no longer knows this browser/);
  await screen.findByText(/^Nothing is stored about you/);
  await sendCode("abc");
  expect(await screen.findByText(/Your answer is sent to Anthropic/)).toBeTruthy();
});

test("a right code on a site without a model says so", async () => {
  const offline = { username: null, answers: 0, provider: "fake" };
  fakeServer({ "POST /me/invite": () => Response.json(offline) });
  render(<App />);
  await sendCode("abc");
  expect((await screen.findByRole("alert")).textContent).toMatch(/no AI model is turned on/);
});

test.each([
  [409, "username_taken", /name is taken/],
  [429, "too_many_requests", /Too many tries/],
])("a refused account says why: %s %s", async (status, error, message) => {
  fakeServer({ "POST /accounts": () => refuse(status, error) });
  render(<App />);
  (await fill("Account", "kart", PASSWORD))(0);
  expect((await screen.findByRole("alert")).textContent).toMatch(message);
});

test("signing in shows that account's Map, and signing out clears the page", async () => {
  const server = fakeServer();
  render(<App />);
  (await fill("Account", "kart", PASSWORD))(1);
  expect(await screen.findByRole("button", { name: /^Putting off a task, 1 answer/ })).toBeTruthy();

  press("Sign out");
  await firstVisit();
  expect(server.log()).toContain("DELETE /sessions token-1");
  expect(savedSession()).toBeNull();
});

test("signing out works when the server cannot be told", async () => {
  fakeServer({ "DELETE /sessions": () => Promise.reject(new TypeError()) }).remember({
    token: "t",
    username: "kart",
  });
  render(<App />);
  await screen.findByText("kart");
  press("Sign out");
  await firstVisit();
  expect(savedSession()).toBeNull();
});

test("a guest is told that signing in leaves their answers behind", async () => {
  fakeServer().remember({ token: "guest", username: null });
  render(<App />);
  expect(await screen.findByText(/does not move into that account \(1 answer\)/)).toBeTruthy();
});

test("deleting asks once in the page, and keeping it changes nothing", async () => {
  const confirm = vi.spyOn(window, "confirm");
  const server = fakeServer();
  server.remember({ token: "guest", username: null });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  press("Delete everything");
  expect(screen.getByText(/It cannot be undone/)).toBeTruthy();
  expect(document.activeElement?.textContent).toBe("Keep it");
  press("Keep it");
  expect(screen.queryByText(/It cannot be undone/)).toBeNull();
  expect(server.log().filter((line) => line.startsWith("DELETE"))).toEqual([]);
  expect(confirm).not.toHaveBeenCalled();
});

test("a guest who deletes everything is back at a first visit", async () => {
  const server = fakeServer();
  server.remember({ token: "guest", username: null });
  render(<App />);
  await send();
  await screen.findByText(ENTRY.analysis.reflection);
  press("Delete everything");
  press("Delete for good");
  await firstVisit();
  expect(screen.getByText("Everything is deleted.")).toBeTruthy();
  expect(screen.queryByText(TEXT)).toBeNull();
  expect(server.log()).toContain("DELETE /me guest");
  expect(savedSession()).toBeNull();
});

test("an account can delete its answers and stay", async () => {
  const server = fakeServer();
  server.remember({ token: "t", username: "kart" });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  press("Delete my answers");
  press("Delete for good");
  expect(await screen.findByText(/^0 answers stored/)).toBeTruthy();
  expect(screen.getByText("Example with made-up answers")).toBeTruthy();
  expect(screen.getByText("kart")).toBeTruthy();
  expect(server.log()).toContain("DELETE /me/answers t");
});

test("a delete that fails says so and keeps the page", async () => {
  fakeServer({ "DELETE /me": () => new Response("", { status: 500 }) }).remember({
    token: "guest",
    username: null,
  });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  press("Delete everything");
  press("Delete for good");
  expect(await screen.findByText(/went wrong on the server/)).toBeTruthy();
  expect(savedSession()).toEqual({ token: "guest", username: null });
});

test("a wrong password puts the focus back in its field", async () => {
  fakeServer({ "POST /sessions": () => refuse(401, "wrong_username_or_password") });
  render(<App />);
  (await fill("Account", "kart", PASSWORD))(1);
  await screen.findByText("No account has that name and password.");
  expect(document.activeElement).toBe(screen.getAllByLabelText("Password")[1]);
});

test("a token refused late does not take the new guest's token with it", async () => {
  let arrive = (_: Response) => {};
  const slow = new Promise<Response>((resolve) => (arrive = resolve));
  let asked = 0;
  const me = { username: null, answers: 1, provider: "fake" };
  const server = fakeServer({ "GET /me": () => (asked++ ? Response.json(me) : slow) });
  server.remember({ token: "old", username: null }, false);
  render(<App />);
  await send();
  await screen.findByText(ENTRY.analysis.reflection);
  await act(async () => arrive(refuse(401, "not_signed_in")));
  expect(savedSession()).toEqual({ token: "token-1", username: null });
});

test("the thanks for feedback goes when everything is deleted", async () => {
  fakeServer().remember({ token: "guest", username: null });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  fireEvent.change(screen.getByLabelText(/^What confused you/), { target: { value: "The Map." } });
  press("Send feedback");
  await screen.findByText("Thanks, it was saved.");
  press("Delete everything");
  press("Delete for good");
  await firstVisit();
  expect(screen.queryByText("Thanks, it was saved.")).toBeNull();
});

test("the data can be downloaded as a file", async () => {
  let file: Blob | undefined;
  URL.createObjectURL = vi.fn((blob) => {
    file = blob as Blob;
    return "blob:it";
  });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  fakeServer().remember({ token: "t", username: "kart" });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  press("Download my data");
  await waitFor(() => expect(click).toHaveBeenCalled());
  expect((click.mock.contexts[0] as HTMLAnchorElement).download).toBe("depth-map-answers.json");
  expect(JSON.parse(await file!.text())).toEqual({ username: "kart", entries: [] });
});
