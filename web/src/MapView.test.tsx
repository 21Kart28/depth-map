import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { MapResponse } from "./api";
import { day } from "./kinds";
import { MapView } from "./MapView";
import sampleJson from "./sample.json";

const sample = sampleJson as unknown as MapResponse;
const EMPTY = { themes: [], emerging: [], branches: sample.branches, moments: [], links: [] };
const button = (name: string | RegExp) => screen.getByRole("button", { name });

// the person's own Map, here with the same answers as the example
function show(map: MapResponse = sample) {
  const onAction = vi.fn();
  render(<MapView map={map} error={null} onAction={onAction} onSummary={vi.fn()} />);
  return onAction;
}

// jsdom does not lay out the page, so it has no scrollIntoView
beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

test("an empty Map shows the example and says so before it", () => {
  show(EMPTY);
  const label = screen.getByText("Example with made-up answers");
  const theme = button(/^Holding something back, 6 answers:/);
  expect(label.compareDocumentPosition(theme)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(screen.getByText(/^Your own Map has no theme in it yet/)).toBeTruthy();
});

test("does not call the Map empty before it has loaded", () => {
  render(<MapView map={null} error={null} onAction={vi.fn()} onSummary={vi.fn()} />);
  expect(screen.queryByText(/no theme in it yet/)).toBeNull();
  expect(screen.getByText(/^Your own Map shows here once the server answers/)).toBeTruthy();
});

test("answers without a theme leave the example up, and the own Map is one click away", () => {
  show({ ...sample, themes: [], emerging: [] });
  expect(screen.getByText(/^Your own Map has no theme in it yet/)).toBeTruthy();
  fireEvent.click(button("See my own Map"));
  expect(screen.queryByText("Example with made-up answers")).toBeNull();
});

test("the person's own Map is not called an example, and the example is one click away", () => {
  show();
  expect(screen.queryByText("Example with made-up answers")).toBeNull();
  fireEvent.click(button("See an example Map"));
  expect(screen.getByText("Example with made-up answers")).toBeTruthy();
  fireEvent.click(button("See my own Map"));
  expect(screen.queryByText("Example with made-up answers")).toBeNull();
});

test("a folded branch shows what keeps coming back, and opens to show the rest", () => {
  show();
  expect(button(/^Holding something back, 6 answers:/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Friendships/ })).toBeNull();
  const people = button("People +2 folded, 5 themes");
  expect(people.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(people);
  expect(button(/^Friendships, 1 answer:/)).toBeTruthy();
  expect(people.getAttribute("aria-expanded")).toBe("true");
});

test("before anything has come back, every branch starts open", () => {
  const first = sample.moments[0].entry_id;
  const seenOnce = sample.themes
    .filter((theme) => theme.entry_ids[0] === first)
    .map((theme) => ({ ...theme, entry_ids: [first], recurring_since: null }));
  show({ ...EMPTY, emerging: seenOnce, moments: sample.moments.slice(0, 1) });
  fireEvent.click(button("See my own Map"));
  expect(button(/^Holding something back, 1 answer:/)).toBeTruthy();
  expect(screen.queryByRole("slider")).toBeNull();
});

test("connecting two themes does not fold the others away", () => {
  const [one, two] = sample.themes.map((theme) => ({ ...theme, recurring_since: null }));
  const links = [{ source: one.id, target: one.id, label: "helps with", drawn_at: "" }];
  show({ ...sample, themes: [], emerging: [one, two], links });
  fireEvent.click(button("See my own Map"));
  expect(button(new RegExp(`^${two.label}, `))).toBeTruthy();
});

test("a day is the visitor's own, also in the evening", () => {
  vi.stubEnv("TZ", "America/Los_Angeles");
  expect(day("2026-12-28T02:30:00Z")).toBe("Dec 27");
  vi.unstubAllEnvs();
});

test("picking a theme shows its answers and moves the focus there; Escape goes back", () => {
  show();
  const theme = button(/^Holding something back, 6 answers:/);
  fireEvent.click(theme);
  expect(document.activeElement).toBe(screen.getByRole("heading", { name: "Holding something back" }));
  expect(screen.getByText(/Priya took my bike again/)).toBeTruthy();
  expect(screen.getByText(/in 3 of 24 answers \(Oct 8, Nov 11, Nov 17\)/)).toBeTruthy();
  expect(screen.getByText("Times it went the other way")).toBeTruthy();

  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(screen.queryByText(/Priya took my bike again/)).toBeNull();
  expect(document.activeElement).toBe(theme);
});

test("only the person says what a theme did for them, and it is sent as a mark", () => {
  const onAction = show();
  fireEvent.click(button(/^Holding something back, 6 answers:/));
  const group = within(screen.getByRole("group", { name: "What it did for you on Oct 29" }));
  expect(group.getByRole("button", { name: "Got in the way" }).getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(group.getByRole("button", { name: "Both" }));
  expect(onAction).toHaveBeenCalledWith({
    action: "mark",
    theme_id: "holding-back",
    entry_ids: ["s09"],
    effect: "both",
  });
});

test("a connection is drawn in the person's words and can be removed", () => {
  show(EMPTY);
  fireEvent.click(button(/^Work or school, 4 answers:/));
  fireEvent.change(screen.getByLabelText("How they connect"), { target: { value: "" } });
  expect((button("Add connection") as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Your words"), { target: { value: "eats into" } });
  fireEvent.change(screen.getByLabelText("The other theme"), { target: { value: "routine-and-sleep" } });
  fireEvent.click(button("Add connection"));
  expect(screen.getByText("eats into", { selector: "em" })).toBeTruthy();
  fireEvent.click(button("Remove"));
  expect(screen.queryByText("eats into")).toBeNull();
});

test("a theme can be renamed, taken off the Map and put back", () => {
  show(EMPTY);
  fireEvent.click(button(/^Work or school, 4 answers:/));
  fireEvent.change(screen.getByLabelText("Your words for it"), { target: { value: "The lab" } });
  fireEvent.click(button("Rename"));
  expect(button(/^The lab, 4 answers:/)).toBeTruthy();
  fireEvent.click(button("Take it off my Map"));
  expect(screen.queryByRole("button", { name: /^The lab/ })).toBeNull();
  fireEvent.click(button("Put it back"));
  expect(button(/^The lab, 4 answers:/)).toBeTruthy();
});

test("an earlier date shows only the answers up to then", () => {
  show();
  fireEvent.change(screen.getByRole("slider"), { target: { value: "4" } });
  expect(button(/^Holding something back, 2 answers:/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Work or school/ })).toBeNull();
  expect(screen.getByRole("slider").getAttribute("aria-valuetext")).toBe("Oct 8, 4 answers");
});

test("a new answer shows on the Map after the slider was moved back to the end", () => {
  const { rerender } = render(<MapView map={sample} error={null} onAction={vi.fn()} onSummary={vi.fn()} />);
  const slider = screen.getByRole("slider") as HTMLInputElement;
  fireEvent.change(slider, { target: { value: "4" } });
  fireEvent.change(slider, { target: { value: "24" } });
  const more = { ...sample, moments: [...sample.moments, { ...sample.moments[23], entry_id: "new" }] };
  rerender(<MapView map={more} error={null} onAction={vi.fn()} onSummary={vi.fn()} />);
  expect(slider.value).toBe("25");
});

test("a theme that was taken off is not named in the panels of the others", () => {
  show(EMPTY);
  fireEvent.click(button(/^Expecting to be turned down, 3 answers:/));
  fireEvent.click(button("Take it off my Map"));
  expect(document.activeElement).toBe(button("Put it back"));
  fireEvent.click(button(/^Holding something back, 6 answers:/));
  expect(screen.queryByText("Mentioned together")).toBeNull();
});

test("a theme the server kept is not called off the Map", () => {
  show();
  fireEvent.click(button(/^Work or school, 4 answers:/));
  fireEvent.click(button("Take it off my Map"));
  expect(screen.queryByText(/is off the Map/)).toBeNull();
});

test("the list holds every theme with its counts", () => {
  show();
  fireEvent.click(button("Show as a list"));
  for (const theme of [...sample.themes, ...sample.emerging]) expect(button(theme.label)).toBeTruthy();
  expect(screen.getByText(/6 answers \(1 helped, 3 got in the way, 2 not marked\)/)).toBeTruthy();
});

test("a filter also finds the folded themes, and works in the list", () => {
  show();
  expect(screen.queryByRole("button", { name: /^Reaching for a distraction/ })).toBeNull();
  fireEvent.click(button("Both"));
  expect(button(/^Reaching for a distraction, 1 answer:/)).toBeTruthy();
  fireEvent.click(button("Show as a list"));
  expect(button("Reaching for a distraction")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Holding something back" })).toBeNull();
});

test("a branch says what belongs on it, and closing it goes back to the branch", () => {
  show();
  const people = button("People +2 folded, 5 themes");
  fireEvent.click(people);
  expect(screen.getByRole("heading", { name: "People" })).toBeTruthy();
  fireEvent.click(button("Close"));
  expect(screen.queryByRole("heading", { name: "People" })).toBeNull();
  expect(document.activeElement).toBe(people);
});

test("the other views show the order inside a moment and both pulls", () => {
  show();
  fireEvent.click(button("With people"));
  expect(screen.getByText("Handed the key back like it was nothing")).toBeTruthy();
  fireEvent.click(button("Stay or change"));
  expect(screen.getByText("Reasons to stay the same")).toBeTruthy();
});

// two answers of a visitor, on a theme the example has twice and on one it does not have
const mine = (id: string, themes: string[]) => ({
  ...sample.moments[0],
  entry_id: id,
  created_at: "2026-12-26T10:00:00Z",
  text: "I asked for Friday off.",
  themes,
});
const FIRST_DAY = [mine("m1", ["naming-a-need"]), mine("m2", ["avoiding-decision"])];
const OWN: MapResponse = {
  ...EMPTY,
  moments: FIRST_DAY,
  emerging: FIRST_DAY.map(({ entry_id, themes: [id] }) => ({
    ...sample.emerging[0],
    id,
    label: id === "naming-a-need" ? "Naming a need out loud" : "Sitting on a decision",
    entry_ids: [entry_id],
    prompted_count: 0,
    co_occurring: [],
    contradicting_entry_ids: [],
    marks: {},
  })),
};

test("the first answers of a visitor are on the example, marked as theirs", () => {
  const onAction = show(OWN);
  expect(screen.getByText("Made-up answers, plus yours")).toBeTruthy();
  expect(button(/^Sitting on a decision, 1 answer, 1 of them yours:/)).toBeTruthy();
  fireEvent.click(button(/^Naming a need out loud, 3 answers, 1 of them yours:/));
  expect(screen.getByText(/1 of them yours, the rest made up/)).toBeTruthy();
  expect(screen.getByText(/^Dec 26, your answer/)).toBeTruthy();
  expect(screen.getByText(/^Dec 26: Naming a need out loud has now come up in 3 answers/)).toBeTruthy();

  const group = within(screen.getByRole("group", { name: "What it did for you on Dec 26" }));
  fireEvent.click(group.getByRole("button", { name: "Helped" }));
  expect(group.getByRole("button", { name: "Helped" }).getAttribute("aria-pressed")).toBe("true");
  expect(onAction).not.toHaveBeenCalled();
});

test("the own Map has only the visitor's answers, and the list says which are theirs", () => {
  show(OWN);
  fireEvent.click(button("Show as a list"));
  expect(screen.getAllByText(/, 1 of them yours/)).toHaveLength(2);
  fireEvent.click(button("See my own Map"));
  expect(screen.queryByText(/plus yours/)).toBeNull();
  expect(button(/^Naming a need out loud, 1 answer:/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Holding something back/ })).toBeNull();
});

test("once a theme of their own has come back, the example has no answers of theirs", () => {
  show({ ...sample, moments: [...sample.moments, ...FIRST_DAY] });
  fireEvent.click(button("See an example Map"));
  expect(screen.getByText("Example with made-up answers")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /yours/ })).toBeNull();
});

test("playing holds on the answer that makes a theme come back, and says so", () => {
  vi.useFakeTimers();
  show();
  const slider = screen.getByRole("slider") as HTMLInputElement;
  fireEvent.click(button("Play from the start"));
  expect(slider.value).toBe("1");
  expect(screen.queryByText(/has now come up/)).toBeNull();
  fireEvent.click(button("Pause"));
  fireEvent.change(slider, { target: { value: "9" } });
  const line = "Oct 29: Holding something back has now come up in 3 answers over 31 days.";
  expect(screen.getByText(line)).toBeTruthy();
  fireEvent.click(button("Play from here"));
  act(() => vi.advanceTimersByTime(1400));
  expect(slider.value).toBe("9");
  act(() => vi.advanceTimersByTime(100));
  expect(slider.value).toBe("10");
  vi.useRealTimers();
});

test("the panel counts out of all answers, and the lens says that software worded it", () => {
  show();
  fireEvent.click(button(/^Holding something back, 6 answers:/));
  expect(screen.getByText(/^In 6 of your 24 answers, Sep 28 to Dec 11\./)).toBeTruthy();
  fireEvent.click(button("See an example Map"));
  fireEvent.click(button(/^Holding something back, 6 answers:/));
  expect(screen.getByText(/^In 6 of 24 answers, Sep 28 to Dec 11\./)).toBeTruthy();
  fireEvent.click(button("With people"));
  expect(screen.getByText(/^Software worded these/)).toBeTruthy();
});
