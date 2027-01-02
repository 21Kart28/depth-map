import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { fakeServer, fillInBrowser, refuse } from "../fakeServer";
import { savedSession } from "../session";
import { CONSENT_VERSION } from "./Consent";
import { codeIn, keepInvitation, keptInvitation } from "./invited";

const PASSWORD = "correct horse battery";
const INVITATION = { therapist: "Dr. Ruiz", emergency: "Call 911 or 988." };

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const title = () => screen.getByRole("heading", { level: 1 }).textContent;
const sent = (server: ReturnType<typeof fakeServer>) => server.log().filter((line) => line.startsWith("POST"));

function open(overrides: Parameters<typeof fakeServer>[0] = {}) {
  const server = fakeServer({
    "GET /invitations/abc": () => Response.json(INVITATION),
    "POST /me/therapist": () => {
      for (const person of server.people.values()) person.has_therapist = true;
      return Response.json({}, { status: 201 });
    },
    "GET /me/sharing": () => Response.json({ allowed: true, choices: [], shares: [], ended: [], views: [] }),
    ...overrides,
  });
  history.replaceState(null, "", "/#invite/abc");
  return server;
}

const first = () => screen.findByRole("heading", { level: 1, name: /^Dr. Ruiz invites you/ });

test("the first page says who asks, that no is fine, and what to do in an emergency", async () => {
  const server = open();
  render(<App />);
  await first();
  const main = screen.getByRole("main").textContent!;
  expect(main).toMatch(/You can say no, now or later, without giving a reason/);
  expect(main).toMatch(/does not change your care/);
  expect(main).toMatch(/It does not write back to you/);
  expect(main).toMatch(/In an emergency between sessions, Dr. Ruiz says: "Call 911 or 988."/);
  expect(main).toMatch(/18 and over/);
  // the two answers look the same
  const yes = screen.getByRole("button", { name: "Go on" });
  expect(yes.className).toBe(screen.getByRole("button", { name: "No, thank you" }).className);
  expect(sent(server)).toEqual([]);
});

test("no is the end of it: nothing is sent, and no reason is asked", async () => {
  const server = open();
  render(<App />);
  await first();
  press("No, thank you");
  expect(title()).toBe("That is fine");
  expect(screen.getByText("Nothing was stored.")).toBeTruthy();
  expect(screen.getByText(/^Dr. Ruiz sees only that this invitation is not accepted/)).toBeTruthy();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(sent(server)).toEqual([]);
  expect(localStorage.length + sessionStorage.length).toBe(0);
  press("Back to the invitation");
  await first();
});

test("the AI is asked about by itself, unticked, and no has an answer of its own", async () => {
  const server = open();
  render(<App />);
  await first();
  press("Go on");
  expect(title()).toBe("How your answers are read");
  const go = screen.getByRole<HTMLButtonElement>("button", { name: "Continue" });
  expect(screen.getByRole<HTMLInputElement>("checkbox").checked).toBe(false);
  expect(go.disabled).toBe(true);
  const main = screen.getByRole("main").textContent!;
  expect(main).toMatch(/goes to Anthropic.*up to 2 years.*The person who runs this site can read/);
  expect(main).toMatch(/they also get a short AI wording/);
  expect(main).toMatch(/a database run by Neon/);
  press("I would rather not");
  expect(screen.getByText(/^Nothing was sent to the AI model/)).toBeTruthy();
  expect(sent(server)).toEqual([]);
});

async function agree() {
  await first();
  press("Go on");
  fireEvent.click(screen.getByRole("checkbox"));
  press("Continue");
}

async function fill() {
  fireEvent.change(await screen.findByLabelText("Sign-in name"), { target: { value: "sam" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: PASSWORD } });
  fireEvent.submit(screen.getByLabelText("Sign-in name").closest("form")!);
}

test("a new account is made before the last yes, and then the questions start", async () => {
  const server = open();
  render(<App />);
  await agree();
  expect(title()).toBe("Make an account");
  await fill();
  expect(await screen.findByRole("heading", { level: 1, name: "Answer questions for Dr. Ruiz?" })).toBeTruthy();
  expect(sent(server)).toEqual(["POST /accounts"]);

  // not the name for signing in, which a therapist would not know
  const field = screen.getByLabelText("What does Dr. Ruiz call you?");
  expect(field).toHaveProperty("value", "");
  expect(field).toHaveProperty("required", true);
  fireEvent.change(field, { target: { value: "Sam R." } });
  press("Accept the invitation");
  await waitFor(() => expect(title()).toBe("Today"));
  expect(sent(server)).toEqual(["POST /accounts", "POST /me/therapist token-1"]);
  expect(server.body("PUT /me/name")).toEqual({ name: "Sam R." });
  expect(server.body("POST /me/therapist")).toEqual({ code: "abc", consent_version: CONSENT_VERSION });
  expect(savedSession()!.side).toBe("client");
  expect(keptInvitation()).toBeNull();
});

test("no after the account is made connects nobody, and does not say that nothing was stored", async () => {
  const server = open();
  render(<App />);
  await agree();
  await fill();
  await screen.findByRole("heading", { level: 1, name: "Answer questions for Dr. Ruiz?" });
  press("No, thank you");
  expect(screen.getByText(/^You are not connected\. Your account is still here\./)).toBeTruthy();
  expect(sent(server)).toEqual(["POST /accounts"]);
  expect(keptInvitation()).toBeNull();

  press("Delete it");
  expect(await screen.findByText("Everything is deleted.")).toBeTruthy();
  expect(server.log()).toContain("DELETE /me token-1");
  expect(savedSession()).toBeNull();
});

test("an account with answers in it is not deleted from here", async () => {
  const server = open();
  server.remember({ token: "t", username: "sam", side: "journal" }, true, { answers: 3 });
  render(<App />);
  await first();
  await waitFor(() => expect(server.log()).toContain("GET /map t"));
  press("No, thank you");
  expect(screen.queryByRole("button", { name: "Delete it" })).toBeNull();
  expect(screen.getByRole("link", { name: "Delete it under Settings" }).getAttribute("href")).toBe("#settings");
});

test("whoever comes back from Google has read it all before, and is asked the last thing", async () => {
  keepInvitation("abc");
  const server = open();
  server.remember({ token: "t", username: "sam", side: "none" }, true, { answers: 0 });
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "Answer questions for Dr. Ruiz?" })).toBeTruthy();
});

test("a therapist cannot accept one", async () => {
  const server = open();
  server.remember({ token: "t", username: "theo", side: "therapist" }, true, { role: "therapist" });
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "This invitation is for a client" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Go on" })).toBeNull();
});

test("a code that no longer works says so", async () => {
  open({ "GET /invitations/abc": () => refuse(404, "wrong_invitation") });
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "This invitation is not open" })).toBeTruthy();
  expect(screen.getByText("Ask your therapist for a new one.")).toBeTruthy();
  expect(screen.getByLabelText("Code from your therapist")).toBeTruthy();
  // trying the same one again cannot help
  expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("a server that does not answer can be asked again", async () => {
  open({ "GET /invitations/abc": () => new Response("", { status: 500 }) });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toMatch(/went wrong on the server/);
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("an invitation that was used in the meantime says so, and the page stays", async () => {
  const server = open({ "POST /me/therapist": () => refuse(404, "wrong_invitation") });
  server.remember({ token: "t", username: "sam", side: "none" }, true, { answers: 0 });
  render(<App />);
  await agree();
  fireEvent.change(screen.getByLabelText("What does Dr. Ruiz call you?"), { target: { value: "Sam" } });
  press("Accept the invitation");
  expect((await screen.findByRole("alert")).textContent).toMatch(/invitation/i);
  expect(title()).toBe("Answer questions for Dr. Ruiz?");
});

test("the code is found in a link, and by itself", () => {
  expect(codeIn(" abc ")).toBe("abc");
  expect(codeIn("https://depth.example/#invite/abc")).toBe("abc");
});
