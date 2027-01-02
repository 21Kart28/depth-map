import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, expect, test, vi } from "vitest";
import type { ClientPage } from "../api";
import { worldAt } from "../demo/world";
import { MAYA, manyAnswers, pageOf } from "../fakePage";
import { ClientPageView, type Tab } from "./ClientPageView";
import { cut } from "./words";

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const maybe = (name: string | RegExp) => screen.queryByRole("button", { name });
const heading = (name: string | RegExp) => screen.getByRole("heading", { name });
const words = (text: string) => text.split(/\s+/).filter(Boolean).length;

type More = { start?: Tab; readOnly?: boolean };

function show(page: ClientPage, { start = "brief", readOnly = false }: More = {}) {
  const onSession = vi.fn(async () => {});
  const onAgreed = vi.fn(async () => {});
  const onEnd = vi.fn(async () => {});
  function App() {
    const [tab, setTab] = useState(start);
    const writes = readOnly ? {} : { onSession, onAgreed, onEnd };
    return <ClientPageView page={page} tab={tab} onTab={setTab} readOnly={readOnly} {...writes} />;
  }
  const { container } = render(<App />);
  return { onSession, onAgreed, onEnd, container };
}

beforeEach(() => {
  window.scrollTo = vi.fn() as never;
  Element.prototype.scrollIntoView = vi.fn();
});

test("the brief has its parts in the order of a session, and its limits at the end", () => {
  show(pageOf(MAYA));
  const names = screen.getAllByRole("heading").map((one) => one.textContent);
  expect(names).toEqual([
    "Before your session with Maya",
    "Maya wants to talk about",
    "Agreed last time",
    "New since Dec 19",
    "Marked as helped",
    "Themes in shared answers",
  ]);
  expect(screen.getByText(/There may be more/)).toBeTruthy();
  expect(screen.getByText(/Answers and lines that the check flags are never shown, and you are not told/)).toBeTruthy();
});

// the map, the tabs and what is a link, such as the name of a theme, are not counted. An older answer
// that helped is, though it is a button
test("the brief is no longer than 420 words, and no answer stands in it twice", () => {
  const demo = worldAt(Date.now()).pages["share-maya"];
  for (const page of [demo, pageOf(MAYA), pageOf(manyAnswers(60))]) {
    const { container } = show(page);
    const copy = container.cloneNode(true) as HTMLElement;
    copy.querySelectorAll("svg, nav, button:not(.closed button), .tools").forEach((part) => part.replaceWith(" "));
    copy.querySelectorAll("*").forEach((part) => part.append(" "));
    expect(words(copy.textContent!)).toBeLessThanOrEqual(420);
    for (const answer of page.answers) {
      const start = cut(answer.text, 45).start;
      expect(container.textContent!.split(start).length).toBeLessThanOrEqual(2);
    }
    container.remove();
  }
});

test("a theme says when the question had asked about it, and a few words stand under their question", () => {
  const page = pageOf(MAYA);
  const newest = page.answers.at(-1)!;
  const few = { ...newest, text: "Yes, again.", asked: newest.themes.slice(0, 1) };
  const { container } = show({ ...page, answers: [...page.answers.slice(0, -1), few] });
  const shown = container.querySelector(`[data-answer="${few.id}"]`)!;
  expect(shown.querySelector(".note")!.textContent).toBe(few.question);
  expect(shown.textContent).toContain("(asked)");
  // enough words need no question
  const long = [...container.querySelectorAll("[data-answer]")].find((one) => one !== shown)!;
  expect(long.querySelector(".note")).toBeNull();
});

test("every new answer stands there, newest first, with all of its themes", () => {
  const page = pageOf(MAYA);
  show(page);
  const fresh = heading("New since Dec 19").closest("section")!;
  expect(within(fresh).getByText("Maya marked this as helped")).toBeTruthy();
  const shown = [...fresh.querySelectorAll("[data-answer]")];
  expect(shown.map((one) => one.getAttribute("data-answer"))).toEqual(page.brief.new);
  for (const one of shown) {
    const { themes } = page.answers.find(({ id }) => id === one.getAttribute("data-answer"))!;
    expect(one.querySelectorAll(".theme")).toHaveLength(themes.length);
  }
});

test("the rows, the map and its list agree on what came up again", () => {
  const page = worldAt(Date.now()).pages["share-maya"];
  show(page);
  const rows = within(screen.getByRole("table")).getAllByRole("rowheader").map((one) => one.textContent);
  expect(rows).toHaveLength(page.map.themes.length + 1);
  expect(document.querySelectorAll(".map-theme[data-again] .map-name")).toHaveLength(page.map.themes.length);
  expect(button(`${page.map.emerging.length} themes came up once or twice`)).toBeTruthy();
});

// her newest answer with more in it than a brief has room for
const WORDY = MAYA.map((given, index) =>
  index === MAYA.length - 1 ? { ...given, text: `${given.text} ${"And so it went on. ".repeat(9)}That was Thursday.` } : given,
);

test("a long answer is cut at the end of a sentence and opens in its place", () => {
  show(pageOf(WORDY));
  expect(screen.queryByText(/That was Thursday/)).toBeNull();
  fireEvent.click(button(/^Read the rest, \d+ more words$/));
  expect(screen.getByText(/That was Thursday/)).toBeTruthy();
});

test("on paper every answer of the brief stands in full, because nothing there can be opened", () => {
  const { container } = show(pageOf(WORDY));
  act(() => void window.dispatchEvent(new Event("beforeprint")));
  expect(screen.getByText(/That was Thursday/)).toBeTruthy();
  expect(container.querySelector(".closed, .rest")).toBeNull();
  act(() => void window.dispatchEvent(new Event("afterprint")));
  expect(screen.queryByText(/That was Thursday/)).toBeNull();
});

test("cut never leaves half a sentence", () => {
  expect(cut("I said yes. But I didn't mean it.", 4)).toEqual({ start: "I said yes.", left: 5 });
  const one = "I said yes but I did not mean it at all";
  expect(cut(one, 4)).toEqual({ start: one, left: 0 });
});

test("without the date of a session nothing is called new", () => {
  show(pageOf(MAYA, { last_session_on: null }));
  expect(heading("Newest answers")).toBeTruthy();
  expect(screen.queryByText(/New since/)).toBeNull();
  fireEvent.click(button("Add the date"));
  expect(screen.getByLabelText("Last session")).toBeTruthy();
});

test("with few answers nothing is said to come up again", () => {
  show(pageOf(MAYA.slice(0, 2)));
  expect(screen.getByText(/No shared answers since Dec 19. That alone does not say why/)).toBeTruthy();
  expect(screen.getByText(/Nothing recurring yet. That takes 3 answers over at least 14 days/)).toBeTruthy();
});

test("a client who shared nothing has no map, and an empty line is not read as silence", () => {
  const { container } = show(pageOf([], { agenda: null, agenda_at: null }));
  expect(screen.queryByText("Came up again")).toBeNull();
  expect(container.querySelector(".map-sheet")).toBeNull();
  expect(screen.getByText(/No line to show. If the danger check flags a line/)).toBeTruthy();
  fireEvent.click(button("Map"));
  expect(screen.getByText("Maya has shared no answers yet.")).toBeTruthy();
});

test("dates and the agreed line are written by the therapist, and only by the therapist", async () => {
  const { onSession, onAgreed } = show(pageOf(MAYA));
  fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);
  fireEvent.change(screen.getByLabelText("Last session"), { target: { value: "2026-12-26" } });
  fireEvent.click(button("Save"));
  await waitFor(() =>
    expect(onSession).toHaveBeenCalledWith({ last_session_on: "2026-12-26", next_session_on: "2027-01-08" }),
  );
  await waitFor(() => expect(maybe("Save")).toBeNull());
  fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[1]);
  expect(screen.getByText(/Not for safety plans or anything private/)).toBeTruthy();
  fireEvent.change(screen.getByLabelText("Agreed last time"), { target: { value: " " } });
  fireEvent.click(button("Save"));
  await waitFor(() => expect(onAgreed).toHaveBeenCalledWith(null));
});

test("to stop getting answers is behind the edit of the dates, and asks once", async () => {
  const { onEnd } = show(pageOf(MAYA));
  expect(maybe("Stop getting answers")).toBeNull();
  fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);
  button("Stop getting answers").focus();
  fireEvent.click(button("Stop getting answers"));
  expect(screen.getByText(/^Tell Maya yourself first\. You lose this page at once/)).toBe(document.activeElement);
  fireEvent.click(button("Keep getting answers"));
  expect(onEnd).not.toHaveBeenCalled();
  fireEvent.click(button("Stop getting answers"));
  fireEvent.click(button("Stop getting answers"));
  await waitFor(() => expect(onEnd).toHaveBeenCalledTimes(1));
});

test("the client sees the same page with nothing to change", () => {
  show(pageOf(MAYA), { readOnly: true });
  for (const name of ["Edit", "Copy quotes", "Print"]) expect(maybe(name)).toBeNull();
});

test("a theme in the brief opens the map with its answers", () => {
  show(pageOf(MAYA));
  fireEvent.click(button(/^Holding something back\s*Unvoiced need or view/));
  expect(heading("Maya's map")).toBeTruthy();
  expect(heading("Holding something back")).toBeTruthy();
});

test("the filters list as many answers as the brief counts", () => {
  const page = pageOf(MAYA);
  const { container } = show(page, { start: "answers" });
  fireEvent.click(button(/^Relationships/));
  expect(container.querySelectorAll("blockquote")).toHaveLength(page.brief.moments);
  fireEvent.click(button(/^All/));
  expect(container.querySelectorAll("blockquote")).toHaveLength(page.answers.length);
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "putting-off-task" } });
  expect(container.querySelectorAll("blockquote")).toHaveLength(
    page.answers.filter((answer) => answer.themes.includes("putting-off-task")).length,
  );
});

test("quotes are copied with their dates, and only those that were picked", async () => {
  const writeText = vi.fn(async () => {});
  Object.assign(navigator, { clipboard: { writeText } });
  const page = pageOf(MAYA);
  show(page, { start: "answers" });
  fireEvent.click(button("Copy quotes"));
  const boxes = screen.getAllByRole("checkbox") as HTMLInputElement[];
  // what is new is picked to begin with
  expect(boxes.filter((box) => box.checked)).toHaveLength(page.brief.new.length);
  for (const box of boxes.filter((one) => one.checked).slice(1)) fireEvent.click(box);
  fireEvent.click(button("Copy 1 quote"));
  await waitFor(() => expect(screen.getByText("Copied 1 quote.")).toBeTruthy());
  expect(writeText).toHaveBeenCalledWith(`Maya, Dec 31, 2026: "${page.answers.at(-1)!.text}"`);
});

test("with the keyboard the focus goes on to what a button opened", () => {
  show(worldAt(Date.now()).pages["share-maya"]);
  const press = (name: string | RegExp) => {
    button(name).focus();
    fireEvent.click(button(name));
  };
  const here = () => document.activeElement?.textContent;
  const [line] = screen.getAllByRole("button", { expanded: false });
  const start = line.querySelector("span")!.textContent!.slice(1, 20);
  line.focus();
  fireEvent.click(line);
  expect(here()).toContain(start);
  press("Copy quotes");
  expect(here()).toBe("Copy 5 quotes");
  press(/came up once or twice$/);
  expect(here()).toBe("Maya's map");
});

test("no quote is copied that the therapist cannot see in full, with its tick", () => {
  for (const [page, start] of [
    [pageOf(MAYA), "brief"],
    [pageOf(manyAnswers(60)), "brief"],
    [pageOf(MAYA), "answers"],
  ] as const) {
    const { container } = show(page, { start });
    fireEvent.click(button("Copy quotes"));
    const ticked = screen.getAllByRole("checkbox").filter((box) => (box as HTMLInputElement).checked);
    expect(button(/^Copy \d+ quotes$/).textContent).toBe(`Copy ${ticked.length} quotes`);
    for (const box of ticked) {
      const id = box.closest("[data-answer]")!.getAttribute("data-answer");
      const { text } = page.answers.find((answer) => answer.id === id)!;
      expect(box.closest("[data-answer]")!.querySelector("blockquote")!.textContent).toBe(text);
    }
    container.remove();
  }
});
