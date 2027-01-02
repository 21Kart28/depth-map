import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { MapResponse } from "./api";
import { App } from "./App";
import { fakeServer, fillInBrowser } from "./fakeServer";
import sampleJson from "./sample.json";
import { chooseGuest } from "./session";
import { Summary } from "./Summary";

const sample = sampleJson as unknown as MapResponse;

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const show = (map = sample) => render(<Summary map={map} madeUp={false} />);
const part = (name: string) => screen.getByRole("heading", { name }).closest("section")!;

test("counts the themes that keep coming back, at most five, with two quotes each", () => {
  const { container } = show();
  expect(screen.getByText(/^Sep 28, 2026 to Dec 19, 2026\. 24 answers\.$/)).toBeTruthy();
  const parts = container.querySelectorAll("section");
  expect(parts).toHaveLength(5);
  for (const one of parts) expect(one.querySelectorAll("blockquote")).toHaveLength(2);
  expect(part("Holding something back").textContent).toContain(
    "In 6 of 24 answers, Sep 28 to Dec 11. In 5 of them, the question may have brought it up. My marks: it helped in 1, it got in the way in 3.",
  );
  expect(screen.queryByRole("heading", { name: "Naming a need out loud" })).toBeNull();
  expect(screen.getByText("Sorted by software, which misses themes. Not an assessment.")).toBeTruthy();
});

test("every quote is the person's own, with no answer twice while there are others", () => {
  const { container } = show();
  const quotes = [...container.querySelectorAll("blockquote")].map((quote) =>
    quote.textContent!.slice(quote.querySelector("span")!.textContent!.length + 1),
  );
  for (const quote of quotes) {
    expect(quote.length).toBeLessThanOrEqual(163);
    const start = quote.replace(/\.\.\.$/, "");
    expect(sample.moments.some((moment) => moment.text.startsWith(start))).toBe(true);
  }
  // one theme has no other answers left
  expect(new Set(quotes).size).toBe(9);
  expect(container.textContent).not.toMatch(/valence|arousal|reflection|score/i);
});

test("a theme or one quote can be left off the paper and put back", () => {
  show();
  const box = screen.getByLabelText("Print Holding something back");
  fireEvent.click(box);
  expect(part("Holding something back").className).toBe("left-out");
  fireEvent.click(box);
  expect(part("Holding something back").className).toBe("");
  const quote = within(part("Holding something back")).getAllByLabelText(/^Print the answer of/)[0];
  fireEvent.click(quote);
  expect(quote.closest(".left-out")?.tagName).toBe("DIV");
});

test("before a theme has come back the screen says so, and shows the example's on request", async () => {
  chooseGuest(true);
  fakeServer();
  const print = vi.fn();
  vi.stubGlobal("print", print);
  history.replaceState(null, "", "/#summary");
  render(<App />);
  expect(await screen.findByText(/It starts once a theme has come up in at least 3 answers/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Print" })).toBeNull();

  fireEvent.click(screen.getByRole("link", { name: "See an example" }));
  expect(await screen.findByText(/This is an example. The person and the answers are made up/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Print" }));
  expect(print).toHaveBeenCalledOnce();
  expect(screen.queryByRole("link", { name: "See my own summary" })).toBeNull();
});

test("someone with themes that came back gets their own, also after the example", async () => {
  fakeServer({ "GET /map": () => Response.json(sample) }).remember({ token: "t", username: "kart" });
  history.replaceState(null, "", "/#summary/example");
  render(<App />);
  expect(screen.getByText(/The person and the answers are made up/)).toBeTruthy();
  fireEvent.click(await screen.findByRole("link", { name: "See my own summary" }));
  await waitFor(() => expect(screen.queryByText(/are made up/)).toBeNull());
  expect(screen.getByRole("button", { name: "Print" })).toBeTruthy();
  expect(document.title).toBe("Summary, Depth Map");
});
