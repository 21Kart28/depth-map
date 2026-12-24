import { render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Notice } from "./Notice";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("says when no AI model is behind the replies", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ provider: "fake" }));
  render(<Notice />);
  expect(await screen.findByText(/keyword program instead of an AI model/)).toBeTruthy();
  expect(screen.queryByText(/sent to Anthropic/)).toBeNull();
});

test("says when answers are sent to Anthropic", async () => {
  vi.stubGlobal("fetch", async () => Response.json({ provider: "anthropic" }));
  render(<Notice />);
  expect(await screen.findByText(/sent to Anthropic/)).toBeTruthy();
});
