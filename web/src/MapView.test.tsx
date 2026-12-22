import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { MapView } from "./MapView";

test("says so when no theme has come back", () => {
  render(<MapView map={{ themes: [] }} />);
  expect(screen.getByText(/No theme has come back/)).toBeTruthy();
});

test("lists each theme with its count, dates and passages", () => {
  const theme = {
    id: "putting-off-task",
    label: "Putting off a task",
    count: 3,
    first_seen: "2026-11-01T09:00:00Z",
    last_seen: "2026-11-17T09:00:00Z",
    passages: [
      { entry_id: "a", text: "I put off the landlord call." },
      { entry_id: "b", text: "Still putting it off." },
    ],
  };
  render(<MapView map={{ themes: [theme] }} />);
  expect(screen.getByText("Putting off a task")).toBeTruthy();
  expect(screen.getByText(/3 entries, 2026-11-01 to 2026-11-17/)).toBeTruthy();
  expect(screen.getByText("Still putting it off.")).toBeTruthy();
});
