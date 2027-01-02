import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { MAYA, pageOf } from "../fakePage";
import { FrontPage } from "./FrontPage";

const page = pageOf(MAYA);
const newest = page.answers.at(-1)!;
const answers = [
  { ...page.answers[3], themes: ["Putting things off"] },
  { ...page.answers[4], id: "kept", text: "I walked home the long way.", themes: ["Friendships"] },
];

function show() {
  const onDemo = vi.fn();
  render(<FrontPage page={page} therapist="Dr. Ortiz" answers={answers} onDemo={onDemo} />);
  return onDemo;
}

const place = (id: string) => document.querySelector(`[data-place="${id}"]`)!;
const hero = () => document.querySelector<HTMLElement>(".hero")!;

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => vi.useRealTimers());

test("the headline, one main button and the map are there at once", () => {
  const onDemo = show();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Understand your clients in their own words.");
  expect(hero().querySelectorAll(".main")).toHaveLength(1);
  expect(hero().querySelectorAll(".map-theme[data-again] .map-name").length).toBeGreaterThan(2);
  fireEvent.click(screen.getByRole("button", { name: "Open the demo" }));
  expect(onDemo).toHaveBeenCalledWith();
});

test("the first screen is short, and says what has not been checked", () => {
  show();
  const text = `${document.querySelector(".front > header")!.textContent} ${hero().querySelector(".hero-text")!.textContent}`;
  expect(text.split(/\s+/).length).toBeLessThan(60);
  expect(text).toMatch(/Demo with made-up people. No clinician has reviewed it/);
});

const isDrawn = () => document.querySelector("[data-drawn]") !== null;

test("the map is drawn once in less than 2.5 seconds, and is whole from the start", () => {
  show();
  expect(isDrawn()).toBe(true);
  expect(place("holding-back").getAttribute("aria-label")).toMatch(/: 6 answers/);
  act(() => vi.advanceTimersByTime(2500));
  expect(isDrawn()).toBe(false);
});

test("anything the visitor does ends the motion", () => {
  show();
  fireEvent.keyDown(window, { key: "Tab" });
  expect(isDrawn()).toBe(false);
});

test("nothing moves for someone who asked for less motion", () => {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query.includes("reduce"),
    addEventListener() {},
    removeEventListener() {},
  }));
  show();
  expect(isDrawn()).toBe(false);
  vi.unstubAllGlobals();
});

test("a theme opens its answers, one after the other", () => {
  show();
  act(() => vi.advanceTimersByTime(2000));
  const words = document.querySelector<HTMLElement>(".hero-words")!;
  expect(words.textContent).toContain(newest.text);
  fireEvent.click(place("putting-off-task"));
  const [first, second] = page.answers.filter((one) => one.themes.includes("putting-off-task")).reverse();
  expect(words.textContent).toContain(first.text);
  fireEvent.click(within(words).getByRole("button", { name: "Next answer" }));
  expect(words.textContent).toContain(second.text);
});

test("what the client keeps is not on the therapist's side", () => {
  show();
  const theirs = within(screen.getByRole("region", { name: "What Dr. Ortiz sees" }));
  expect(theirs.getByText(answers[0].text)).toBeTruthy();
  expect(theirs.queryByText("I walked home the long way.")).toBeNull();
  const [, kept] = screen.getAllByRole("button", { name: "Let Dr. Ortiz see it" });
  fireEvent.click(kept);
  expect(theirs.getByText("I walked home the long way.")).toBeTruthy();
  for (const keep of screen.getAllByRole("button", { name: "Keep it to myself" })) fireEvent.click(keep);
  expect(theirs.getByText("No answers.")).toBeTruthy();
});

test("the page before a session begins on it, without links, and leads into the demo", () => {
  const onDemo = show();
  const begins = document.querySelector<HTMLElement>(".begins")!;
  expect(begins.textContent).toContain(page.agenda!);
  expect(begins.textContent).toContain(page.agreed!);
  const shown = [...begins.querySelectorAll("blockquote")].slice(1).map((one) => one.textContent);
  const helped = page.answers.find((one) => page.brief.new.includes(one.id) && Object.keys(one.marks).length)!;
  expect(shown).toEqual([newest.text, helped.text]);
  expect(within(begins).queryAllByRole("button")).toHaveLength(0);
  expect(begins.querySelector(".map-sheet")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Read the whole page in the demo" }));
  expect(onDemo).toHaveBeenCalledWith();
});
