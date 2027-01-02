import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapResponse } from "../api";
import { MAYA, manyAnswers, pageOf } from "../fakePage";
import sampleJson from "../sample.json";
import { PersonMap } from "./PersonMap";

const sample = sampleJson as unknown as MapResponse;
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const maybe = (name: string | RegExp) => screen.queryByRole("button", { name });
const places = () => [...document.querySelectorAll<HTMLElement>(".map-place")];
// the middle of its button, whatever size that has
const where = (id: string) => {
  const { transform, width } = document.querySelector<HTMLElement>(`[data-place="${id}"]`)!.style;
  return transform.match(/[\d.]+/g)!.map((corner) => Math.round(Number(corner) + parseFloat(width) / 2));
};

beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => vi.useRealTimers());

test("each theme is a button that says what the picture shows", () => {
  const page = pageOf(MAYA);
  render(<PersonMap page={page} />);
  expect(places()).toHaveLength(page.themes.length);
  expect(places().filter((place) => place.tabIndex === 0)).toHaveLength(1);
  expect(places().map((place) => place.getAttribute("aria-label")).join()).toMatch(/Holding something back: 6 answers, 2 new since the last session. Recurring/);
});

test("the keyboard goes from theme to theme, opens one, and comes back to it", () => {
  render(<PersonMap page={pageOf(MAYA)} />);
  const [first, second] = places();
  first.focus();
  fireEvent.keyDown(first, { key: "ArrowRight" });
  expect(document.activeElement).toBe(second);
  fireEvent.click(second);
  expect(document.activeElement?.tagName).toBe("H2");
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(document.activeElement).toBe(second);
});

test("the therapist reads, and the words of a theme say what was asked", () => {
  const page = pageOf(MAYA);
  render(<PersonMap page={page} start="holding-back" />);
  const panel = screen.getByRole("complementary");
  expect(within(panel).getByText("Unvoiced need or view")).toBeTruthy();
  expect(panel.textContent).toMatch(/2 of the 6 came after a question that asks about it/);
  expect(maybe(/Rename/)).toBeNull();
  expect(maybe(/Remove/)).toBeNull();
});

test("the owner of the answers can change them", () => {
  const onAction = vi.fn();
  const id = sample.themes[0].id;
  render(<PersonMap map={sample} start={id} onAction={onAction} />);
  expect(maybe(/Rename/)).toBeTruthy();
});

test("at the last session is without the new answers, and nothing has moved", () => {
  const page = pageOf(MAYA);
  render(<PersonMap page={page} />);
  const before = where("holding-back");
  const count = places().length;
  fireEvent.click(button("At last session, Dec 19"));
  expect(button("At last session, Dec 19").getAttribute("aria-pressed")).toBe("true");
  expect(places().length).toBeLessThan(count);
  expect(where("holding-back")).toEqual(before);
});

test("a replay comes to an end by itself with every answer on the map", () => {
  vi.useFakeTimers();
  const page = pageOf(MAYA);
  render(<PersonMap page={page} />);
  fireEvent.click(button("Replay"));
  expect(places().length).toBeLessThan(page.themes.length);
  for (let turn = 0; turn < page.answers.length + 2; turn++) act(() => vi.advanceTimersByTime(1000));
  expect(button("Replay")).toBeTruthy();
  expect(places()).toHaveLength(page.themes.length);
});

test("arranged over time or by what helped, the same themes are there", () => {
  const page = pageOf(manyAnswers(24));
  render(<PersonMap page={page} />);
  fireEvent.click(button("Helped or got in the way"));
  expect(places()).toHaveLength(page.themes.length);
  fireEvent.click(button("Over time"));
  const rows = screen.getAllByRole("list", { name: /^Came up|^Areas/ });
  expect(rows.flatMap((list) => within(list).getAllByRole("button"))).toHaveLength(page.themes.length);
  // one mark for each answer of a theme, at the date of the answer
  const marks = page.answers.flatMap((answer) => answer.themes).length;
  expect(rows.flatMap((list) => [...list.querySelectorAll("button svg")])).toHaveLength(marks);
});

test("the table holds what the map shows", () => {
  const page = pageOf(MAYA);
  render(<PersonMap page={page} />);
  const rows = within(screen.getByRole("table")).getAllByRole("row");
  expect(rows).toHaveLength(page.themes.length + 1);
  const row = rows.find((one) => one.textContent!.startsWith("Holding something back"))!;
  const cells = within(row).getAllByRole("cell").map((cell) => cell.textContent);
  expect(cells[2]).toBe("6");
});

test("it says what the places mean, and never that someone got worse or why", () => {
  const { container } = render(<PersonMap page={pageOf(MAYA)} />);
  expect(container.textContent).toMatch(/In the shaded area: came up again. Outside it: once or twice. Bigger: more answers. Neither means more serious/);
  const denied = "It does not say that one leads to the other.";
  expect(container.textContent).toContain(denied);
  expect(container.textContent!.replace(denied, "")).not.toMatch(/keeps coming back|came up most|worse than|severe|because|leads to|trigger|cause/i);
});

const pairs = () => [...document.querySelectorAll<HTMLElement>(".map-pair")];

test("at rest a line has two answers or more, and with a theme open all of its lines are there", () => {
  const page = pageOf(MAYA);
  render(<PersonMap page={page} />);
  expect(pairs().length).toBeGreaterThan(0);
  for (const pair of pairs()) expect(pair.getAttribute("aria-label")).toMatch(/in the same answer \d+ times/);
  fireEvent.click(document.querySelector('[data-place="work-or-school"]')!);
  const others = new Set(
    page.answers.filter((answer) => answer.themes.includes("work-or-school")).flatMap((answer) => answer.themes),
  );
  expect(pairs()).toHaveLength(others.size - 1);
  expect(within(screen.getByRole("complementary")).getByText("In the same answers")).toBeTruthy();
});

test("a line opens exactly the answers that have both themes, and closing leads back", () => {
  const page = pageOf(MAYA);
  render(<PersonMap page={page} />);
  const both = page.answers.filter((answer) => ["holding-back", "work-or-school"].every((id) => answer.themes.includes(id)));
  fireEvent.click(document.querySelector('[data-pair="holding-back work-or-school"]')!);
  const panel = screen.getByRole("complementary");
  const shown = [...panel.querySelectorAll("blockquote")].map((quote) => quote.textContent);
  expect(shown).toEqual(both.map((answer) => answer.text).reverse());
  expect(panel.textContent).toMatch(new RegExp(`${both.length} answers? mentions? both: .* It does not say that one leads to the other`));
  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  expect(panel.querySelector("blockquote")).toBeNull();
  expect((document.activeElement as HTMLElement).dataset.pair).toBe("holding-back work-or-school");
});

test("the client's own link is dashed on the map, with her words in the panel", () => {
  render(<PersonMap page={pageOf(MAYA)} start="holding-back" />);
  expect(document.querySelectorAll(".map-own")).toHaveLength(1);
  expect(screen.getByRole("complementary").textContent).toMatch(/“then I go over it all night”/);
});
