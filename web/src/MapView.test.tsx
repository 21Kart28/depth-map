import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { MapView } from "./MapView";

test("shows a labeled example when no theme has come back", () => {
  render(<MapView map={{ themes: [] }} />);
  expect(screen.getByText(/Nothing here yet/)).toBeTruthy();
  expect(screen.getByText("Example with made-up answers")).toBeTruthy();
});

test("does not call the Map empty before it has loaded", () => {
  render(<MapView map={null} />);
  expect(screen.queryByText(/Nothing here yet/)).toBeNull();
  expect(screen.getByText("Example with made-up answers")).toBeTruthy();
});

test("lists each theme with its count, dates and passages, and no example", () => {
  const theme = {
    id: "putting-off-task",
    label: "Putting off a task",
    count: 3,
    first_seen: "2026-11-01T18:00:00Z",
    last_seen: "2026-11-21T18:00:00Z",
    passages: [
      { entry_id: "a", created_at: "2026-11-01T18:00:00Z", text: "I put off the landlord call." },
      { entry_id: "b", created_at: "2026-11-06T18:00:00Z", text: "Still putting it off." },
      { entry_id: "c", created_at: "2026-11-21T18:00:00Z", text: "I did it." },
    ],
  };
  const { container } = render(<MapView map={{ themes: [theme] }} />);
  expect(screen.getByText("Putting off a task")).toBeTruthy();
  expect(screen.getByText("3 answers, Nov 1 to Nov 21")).toBeTruthy();
  expect(screen.getByText("Still putting it off.")).toBeTruthy();
  expect(screen.queryByText("Example with made-up answers")).toBeNull();

  const dots = [...container.querySelectorAll<HTMLElement>(".timeline span")];
  expect(dots.map((dot) => dot.style.left)).toEqual(["0%", "25%", "100%"]);
});
