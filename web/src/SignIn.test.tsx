import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { fakeServer, fillInBrowser } from "./fakeServer";
import { savedSession, sideOf } from "./session";

beforeEach(() => {
  fillInBrowser();
  history.replaceState(null, "", "/#signin");
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const title = () => screen.getByRole("heading", { level: 1 }).textContent;

test("there is a way in for each person who can come here, and no journal", () => {
  fakeServer();
  render(<App />);
  expect(title()).toBe("Sign in");
  expect(screen.getAllByRole("heading", { level: 2 }).map((heading) => heading.textContent)).toEqual([
    "You have an invitation",
    "You are a therapist and new here",
  ]);
  expect(screen.queryByRole("button", { name: "Try it without an account" })).toBeNull();
  expect(screen.getByRole("link", { name: "Open the demo" }).getAttribute("href")).toBe("#demo");
  // an older version said these
  expect(document.body.textContent).not.toMatch(/journal/i);
});

test("a therapist's account is made here, and opens the clients", async () => {
  const server = fakeServer({ "GET /therapist/clients": () => Response.json([]) });
  render(<App />);
  press("make an account");
  expect(title()).toBe("Make a therapist's account");
  expect(screen.getByText("For licensed or supervised clinicians. This site does not check that.")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Name your clients see"), { target: { value: "Dr. Ana Ruiz" } });
  fireEvent.change(screen.getByLabelText("Sign-in name"), { target: { value: "dr-ruiz" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse battery" } });
  fireEvent.submit(screen.getByLabelText("Sign-in name").closest("form")!);
  expect(await screen.findByText("No clients yet.")).toBeTruthy();
  expect(server.body("POST /accounts")).toMatchObject({
    username: "dr-ruiz",
    name: "Dr. Ana Ruiz",
    therapist: true,
  });
  expect(savedSession()!.side).toBe("therapist");
});

test("where inviting is switched off, the therapist's form says so before the account is made", async () => {
  fakeServer({ "GET /health": () => Response.json({ provider: "fake", sharing: false }) });
  render(<App />);
  press("make an account");
  await waitFor(() => expect(screen.getByText(/^Inviting real clients is switched off/)).toBeTruthy());
});

const me = (rest: object) => ({ username: "sam", role: "client", has_therapist: false, answers: 0, ...rest });

test.each([
  ["a therapist", me({ role: "therapist" }), undefined, "therapist"],
  ["someone with a therapist", me({ has_therapist: true, answers: 4 }), undefined, "client"],
  ["a new account", me({}), undefined, "none"],
  ["an account with answers", me({ answers: 4 }), undefined, "journal"],
  ["a guest", me({ username: null }), undefined, "journal"],
  ["a journal whose answers were deleted", me({}), "journal", "journal"],
  ["a client who stopped sharing", me({ answers: 4, was_client: true }), "client", "client"],
  ["the same in another browser", me({ answers: 4, was_client: true }), undefined, "client"],
  ["a client who deleted everything", me({}), "client", "none"],
] as const)("the right screens for %s", (_, who, before, side) => {
  expect(sideOf(who, before)).toBe(side);
});
