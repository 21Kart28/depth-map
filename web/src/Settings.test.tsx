import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { fakeServer, fillInBrowser } from "./fakeServer";
import { chooseGuest } from "./session";

beforeEach(() => {
  fillInBrowser();
  history.replaceState(null, "", "/#settings");
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const names = (role: string) => screen.getAllByRole(role).map((item) => item.textContent);

test("an account finds everything here that is not about an answer", async () => {
  fakeServer().remember({ token: "t", username: "kart" });
  render(<App />);
  expect(await screen.findByText(/^1 answer stored/)).toBeTruthy();
  expect(names("button")).toEqual([
    "Crisis lines",
    "Sign out",
    "Download my data",
    "Delete my answers",
    "Delete my account",
    "Dark mode",
    "Use the code",
    "See a recorded reply from an AI model",
    "Send feedback",
  ]);
  const code = screen.getByRole("link", { name: "Code on GitHub" });
  expect(code.getAttribute("href")).toBe("https://github.com/21Kart28/depth-map");
  expect(screen.getByText(/does not diagnose, treat or assess risk/)).toBeTruthy();
  expect(screen.getByText("Everything that is stored, and where")).toBeTruthy();
});

test("a guest can make an account or sign in from here", async () => {
  chooseGuest(true);
  fakeServer();
  render(<App />);
  expect(await screen.findByText(/^Nothing is stored about you/)).toBeTruthy();
  expect(names("button").slice(1, 3)).toEqual(["Make an account", "Sign in"]);
});

test("while the server sleeps the settings open and say what is missing", () => {
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  chooseGuest(true);
  render(<App />);
  expect(screen.getByText(/shows here once the server answers/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Dark mode" })).toBeTruthy();
});
