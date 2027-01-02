import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { hide } from "./fakes";
import { ReadAloud } from "./ReadAloud";
import { readAloud, sentences, stopReading } from "./reading";

const LOCAL = { lang: "en-US", localService: true, default: true, name: "on the device" };
const REMOTE = { lang: "en-US", localService: false, default: true, name: "somewhere else" };
type Speech = { text: string; voice: unknown; onend: () => void };

let voices: unknown[];
let listed: () => void;
let spoken: Speech[];
const cancel = vi.fn();

beforeEach(() => {
  voices = [REMOTE, LOCAL];
  spoken = [];
  cancel.mockClear();
  vi.stubGlobal("SpeechSynthesisUtterance", class {
    constructor(public text: string) {}
  });
  vi.stubGlobal("speechSynthesis", {
    getVoices: () => voices,
    speak: (speech: Speech) => spoken.push(speech),
    cancel,
    addEventListener: (_: string, listener: () => void) => (listed = listener),
    removeEventListener: () => {},
  });
});
afterEach(async () => {
  stopReading();
  await hide(false);
  vi.unstubAllGlobals();
});

const button = () => screen.queryByRole("button");

test("shows nothing while there is no voice on the device", () => {
  voices = [REMOTE];
  render(<ReadAloud text="One." />);
  expect(button()).toBeNull();
  // browsers list their voices late
  voices = [REMOTE, LOCAL];
  act(() => listed());
  expect(button()).toBeTruthy();
});

test("reads one sentence after another with the voice of the device, only after a click", async () => {
  render(<ReadAloud text="One. Two?" />);
  expect(spoken).toHaveLength(0);
  fireEvent.click(button()!);
  expect(spoken.map((speech) => speech.text)).toEqual(["One."]);
  expect(spoken[0].voice).toBe(LOCAL);
  expect(button()!.textContent).toBe("Stop reading");
  await act(async () => spoken[0].onend());
  expect(spoken.map((speech) => speech.text)).toEqual(["One.", "Two?"]);
  await act(async () => spoken[1].onend());
  expect(button()!.textContent).toBe("Read aloud");
});

test("a second click stops it", async () => {
  render(<ReadAloud text="One. Two." />);
  fireEvent.click(button()!);
  await act(async () => void fireEvent.click(button()!));
  expect(cancel).toHaveBeenCalled();
  expect(button()!.textContent).toBe("Read aloud");
  await act(async () => spoken[0].onend());
  expect(spoken).toHaveLength(1);
});

test("stops when the tab is left and when the text goes away", async () => {
  const { unmount } = render(<ReadAloud text="One. Two." />);
  fireEvent.click(button()!);
  await hide(true);
  expect(cancel).toHaveBeenCalledTimes(1);
  fireEvent.click(button()!);
  unmount();
  expect(cancel).toHaveBeenCalledTimes(2);
});

test("a new text takes the place of the one being read", async () => {
  const first = readAloud("One. Two.");
  const second = readAloud("Three.");
  await first;
  expect(spoken.map((speech) => speech.text)).toEqual(["One.", "Three."]);
  stopReading();
  await second;
  expect(cancel).toHaveBeenCalledTimes(2);
});

test("cuts a text into sentences and not into numbers", () => {
  expect(sentences('It cost 3.50. "Really?" he said.\nCall 988')).toEqual(["It cost 3.50.", '"Really?"', "he said.", "Call 988"]);
});
