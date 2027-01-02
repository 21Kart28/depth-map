import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "123.apps.googleusercontent.com");
const { GoogleButton } = await import("./GoogleButton");

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

const button = () => screen.getByRole<HTMLButtonElement>("button", { name: "Continue with Google" });

test("says what Google learns and goes to Google", async () => {
  const assign = vi.fn();
  vi.stubGlobal("location", { ...location, origin: "https://depth.example", assign });
  render(<GoogleButton />);
  const note = document.getElementById(button().getAttribute("aria-describedby")!);
  expect(note?.textContent).toMatch(/no name or email/);
  fireEvent.click(button());
  await waitFor(() => expect(assign).toHaveBeenCalled());
  const to = new URL(assign.mock.calls[0][0]);
  expect(to.origin + to.pathname).toBe("https://accounts.google.com/o/oauth2/v2/auth");
  expect(to.searchParams.get("redirect_uri")).toBe("https://depth.example/");
});

test("nothing happens while it is disabled", () => {
  render(<GoogleButton disabled />);
  fireEvent.click(button());
  expect(sessionStorage.length).toBe(0);
});

test("has Google's own G and no script of Google's", () => {
  const { container } = render(<GoogleButton />);
  const g = container.querySelector("img")!;
  // the name of the button says it already
  expect(g.alt).toBe("");
  expect(g.src).not.toMatch(/^https?:\/\/(?!localhost)/);
  expect(document.querySelector("script")).toBeNull();
});
