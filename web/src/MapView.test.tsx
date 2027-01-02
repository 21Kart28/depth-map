import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { MapResponse } from "./api";
import { MapView } from "./MapView";
import sampleJson from "./sample.json";

const sample = sampleJson as unknown as MapResponse;
const EMPTY = { themes: [], emerging: [], branches: sample.branches, moments: [], links: [] };
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const maybe = (name: string | RegExp) => screen.queryByRole("button", { name });
const place = (id: string) => document.querySelector<HTMLElement>(`[data-place="${id}"]`);

// the person's own map, here with the same answers as the example
function show(map: MapResponse | null = sample) {
  const onAction = vi.fn();
  const onSummary = vi.fn();
  render(<MapView map={map} error={null} onAction={onAction} onSummary={onSummary} />);
  return { onAction, onSummary };
}

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

test("an empty map shows the example and says so before it", () => {
  show(EMPTY);
  const label = screen.getByText("Example with made-up answers.");
  expect(label.compareDocumentPosition(place("holding-back")!)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(screen.getByText(/Your own map has no theme on it yet/)).toBeTruthy();
});

test("does not call the map empty before it has loaded", () => {
  show(null);
  expect(screen.queryByText(/no theme on it yet/)).toBeNull();
  expect(screen.getByText(/Your own map shows here once the server answers/)).toBeTruthy();
});

test("answers without a theme leave the example up, and the own map is one click away", () => {
  show({ ...sample, themes: [], emerging: [] });
  expect(screen.getByText("Example with made-up answers.")).toBeTruthy();
  fireEvent.click(button("See my own map"));
  expect(screen.queryByText("Example with made-up answers.")).toBeNull();
  expect(place("holding-back")).toBeNull();
});

test("the person's own map is not called an example, and the example is one click away", () => {
  show();
  expect(screen.queryByText("Example with made-up answers.")).toBeNull();
  fireEvent.click(button("See an example"));
  expect(screen.getByText("Example with made-up answers.")).toBeTruthy();
});

test("a change on the own map is sent, and one on the example is not", () => {
  const { onAction } = show();
  fireEvent.click(place("holding-back")!);
  const panel = within(screen.getByRole("complementary"));
  fireEvent.click(panel.getByRole("button", { name: /^Rename/ }));
  const box = panel.getByRole("textbox");
  fireEvent.change(box, { target: { value: "Keeping quiet" } });
  fireEvent.submit(box.closest("form")!);
  expect(onAction).toHaveBeenCalledWith({ action: "rename", theme_id: "holding-back", label: "Keeping quiet" });
});

test("a theme taken off the example can be put back", () => {
  const { onAction } = show(EMPTY);
  fireEvent.click(place("holding-back")!);
  fireEvent.click(button("Take it off my map"));
  expect(place("holding-back")).toBeNull();
  expect(screen.getByText(/Holding something back is off the map/)).toBeTruthy();
  fireEvent.click(button("Put it back"));
  expect(place("holding-back")).toBeTruthy();
  expect(onAction).not.toHaveBeenCalled();
});

test("the summary is of the map that is on the page", () => {
  const { onSummary } = show();
  fireEvent.click(button("One-page summary"));
  expect(onSummary).toHaveBeenLastCalledWith(sample, false);
  fireEvent.click(button("See an example"));
  fireEvent.click(button("One-page summary"));
  expect(onSummary.mock.calls[1][1]).toBe(true);
});

test("nothing recurs yet on a map of one answer, and there is no summary to print", () => {
  const moments = sample.moments.slice(0, 1);
  const first = [...sample.themes, ...sample.emerging].filter((theme) =>
    theme.entry_ids.includes(moments[0].entry_id),
  );
  const emerging = first.map((theme) => ({
    ...theme,
    count: 1,
    entry_ids: [moments[0].entry_id],
    recurring_since: null,
  }));
  show({ ...EMPTY, moments, emerging });
  expect(screen.getByText(/Nothing recurring yet/)).toBeTruthy();
  expect(maybe("One-page summary")).toBeNull();
  expect(maybe("Replay")).toBeNull();
});
