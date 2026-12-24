import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { MapView } from "./MapView";

test("the example is labelled before its rows and in each row", () => {
  render(<MapView map={{ themes: [] }} />);
  const label = screen.getByText("Example with made-up answers");
  const rows = screen.getAllByText(/^\d made-up answers, /);
  expect(rows).toHaveLength(3);
  expect(label.compareDocumentPosition(rows[0])).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(screen.getByText(/^Your own Map has nothing in it yet/)).toBeTruthy();
});

test("does not call the Map empty before it has loaded", () => {
  render(<MapView map={null} />);
  expect(screen.queryByText(/nothing in it yet/)).toBeNull();
  expect(screen.getByText("Your own Map shows here once the server answers.")).toBeTruthy();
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
  expect(screen.queryByText(/made-up/)).toBeNull();

  const dots = [...container.querySelectorAll<HTMLElement>(".timeline span")];
  expect(dots.map((dot) => dot.style.left)).toEqual(["0%", "25%", "100%"]);
  expect(container.querySelector<HTMLElement>(".stretch")!.style.right).toBe("0%");
});
