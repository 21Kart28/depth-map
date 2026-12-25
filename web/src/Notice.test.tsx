import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Notice } from "./Notice";

afterEach(() => {
  vi.unstubAllGlobals();
});

// what the server uses when it does not know the person yet
function server(provider: string) {
  vi.stubGlobal("fetch", async () => Response.json({ provider }));
}

test("says when no AI model is behind the replies", async () => {
  server("fake");
  render(<Notice />);
  expect(await screen.findByText(/keyword program instead of an AI model/)).toBeTruthy();
  expect(screen.queryByText(/Anthropic/)).toBeNull();
});

test("says answers may go to Anthropic until the server knows who this is", async () => {
  server("anthropic");
  render(<Notice />);
  expect(await screen.findByText(/may be sent to Anthropic/)).toBeTruthy();
});

test("says what this person gets and not what others get", async () => {
  server("anthropic");
  const { rerender } = render(<Notice provider="fake" />);
  expect(await screen.findByText(/keyword program/)).toBeTruthy();
  expect(screen.queryByText(/Anthropic/)).toBeNull();
  rerender(<Notice provider="anthropic" />);
  expect(screen.getByText(/is sent to Anthropic/)).toBeTruthy();
});
