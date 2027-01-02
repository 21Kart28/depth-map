import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import { TalkButton } from "./TalkButton";
import { TalkTrace } from "./TalkTrace";
import { WORDS } from "./recording";
import type { Talk } from "./useTalk";

beforeEach(() => localStorage.clear());

function talk(change: Partial<Talk> = {}): Talk {
  return {
    state: "off",
    seconds: 0,
    loaded: null,
    error: null,
    supported: true,
    levels: () => [],
    start: vi.fn(),
    stop: vi.fn(),
    cancel: vi.fn(),
    ...change,
  };
}

const PRIVATE = /The recording is not saved or sent\. People near you can hear you\./;
const button = () => screen.getByRole("button") as HTMLButtonElement;
const said = () => screen.getByRole("status").textContent;

test("starts, and says what happens to the voice once it was pressed", () => {
  const off = talk();
  const { rerender } = render(<TalkButton talk={off} />);
  expect(button().getAttribute("aria-label")).toBe("Microphone");
  expect(button().getAttribute("aria-pressed")).toBe("false");
  expect(screen.queryByText(PRIVATE)).toBeNull();
  fireEvent.click(button());
  expect(off.start).toHaveBeenCalled();

  rerender(<TalkButton talk={talk({ state: "starting" })} />);
  expect(screen.getByText(PRIVATE)).toBeTruthy();
  expect(screen.getByText(/English only.*26 MB/)).toBeTruthy();
  rerender(<TalkButton talk={talk({ state: "listening" })} />);
  expect(screen.getByText(PRIVATE)).toBeTruthy();
  // the files are here by the second time
  rerender(<TalkButton talk={talk({ state: "starting" })} />);
  expect(screen.queryByText(/English only/)).toBeNull();
});

test("while it listens the button says Done and the time is not read out", () => {
  const on = talk({ state: "listening", seconds: 24 });
  const { rerender } = render(<TalkButton talk={on} />);
  expect(button().textContent).toBe("Done");
  // the name holds the word on the button, for people who speak to their computer
  expect(button().getAttribute("aria-label")).toBe("Done with the microphone");
  expect(button().getAttribute("aria-pressed")).toBe("true");
  expect(screen.getByText("Listening, 0:24").getAttribute("aria-hidden")).toBe("true");
  expect(screen.getByText(PRIVATE)).toBeTruthy();
  expect(said()).toBe("Listening. Pauses are fine.");
  rerender(<TalkButton talk={{ ...on, seconds: 65 }} />);
  expect(screen.getByText("Listening, 1:05")).toBeTruthy();
  expect(screen.getByText("Still recording. Take your time.")).toBeTruthy();
  expect(said()).toBe("Listening. Pauses are fine.");
  fireEvent.click(button());
  expect(on.stop).toHaveBeenCalled();
});

test("warns before the longest recording ends", () => {
  render(<TalkButton talk={talk({ state: "listening", seconds: 270 })} />);
  expect(screen.getByText(/One recording can last 5 minutes/)).toBeTruthy();
});

test("the last words cannot be interrupted, and the download is shown", () => {
  const { rerender } = render(<TalkButton talk={talk({ state: "finishing", seconds: 9, loaded: 0.4 })} />);
  expect(button().getAttribute("aria-disabled")).toBe("true");
  expect(screen.getByText(/Getting the voice files, 40%/)).toBeTruthy();
  expect(said()).toBe("Writing down the last words.");
  rerender(<TalkButton talk={talk({ seconds: 9 })} />);
  expect(said()).toBe("The microphone is off.");
});

test("says what went wrong, and can be tapped again", () => {
  render(<TalkButton talk={talk({ error: WORDS.download })} />);
  expect(said()).toBe(WORDS.download);
  expect(button().disabled).toBe(false);
});

test("disabled stops a new recording and never the one that runs", () => {
  const { rerender } = render(<TalkButton talk={talk()} disabled />);
  expect(button().disabled).toBe(true);
  rerender(<TalkButton talk={talk({ state: "listening" })} disabled />);
  expect(button().disabled).toBe(false);
});

test("an old browser gets the reason instead of a promise", () => {
  render(<TalkButton talk={talk({ supported: false })} />);
  expect(button().disabled).toBe(true);
  expect(screen.getByText(WORDS.unsupported)).toBeTruthy();
  expect(screen.queryByText(PRIVATE)).toBeNull();
});

test("the line is hidden from screen readers, and drawn only while there is something to draw", () => {
  const { container, rerender } = render(<TalkTrace talk={talk()} />);
  expect(container.firstElementChild!.getAttribute("aria-hidden")).toBe("true");
  expect(container.querySelector("svg")).toBeNull();
  rerender(<TalkTrace talk={talk({ state: "listening" })} />);
  expect(container.querySelector("svg circle")).toBeTruthy();
  rerender(<TalkTrace talk={talk({ state: "finishing" })} />);
  expect(container.querySelector("svg circle")).toBeNull();
});

test("with less motion the line is a plain bar", () => {
  vi.stubGlobal("matchMedia", () => ({ matches: true, addEventListener: () => {}, removeEventListener: () => {} }));
  const { container } = render(<TalkTrace talk={talk({ state: "listening" })} />);
  expect(container.querySelector("svg")).toBeNull();
  expect(container.querySelector(".talk-level")).toBeTruthy();
  vi.unstubAllGlobals();
});
