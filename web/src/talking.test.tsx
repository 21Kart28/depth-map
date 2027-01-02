import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { ENTRY, QUESTION, fakeServer, fillInBrowser } from "./fakeServer";
import { chooseGuest } from "./session";
import type { Talk } from "./voice";

// a microphone the tests speak into
const voice = vi.hoisted(() => ({
  say: (_: string) => {},
  cancel: vi.fn(),
  stop: vi.fn(),
  state: "off" as Talk["state"],
}));

vi.mock("./voice", () => ({
  useTalk: ({ onText }: { onText: (text: string) => void }): Partial<Talk> => {
    voice.say = onText;
    return { state: voice.state, supported: true, cancel: voice.cancel, stop: voice.stop };
  },
  TalkTrace: () => null,
  TalkButton: () => <button type="button">Talk</button>,
  ReadFirst: () => <p>Read this first.</p>,
  ReadAloud: ({ disabled }: { disabled?: boolean }) => (
    <button type="button" disabled={disabled}>
      Read aloud
    </button>
  ),
}));

beforeEach(() => {
  fillInBrowser();
  chooseGuest(true);
  voice.state = "off";
});

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

const box = () => screen.findByLabelText<HTMLTextAreaElement>(QUESTION.text);

test("what is said goes after what was typed, and waits there to be read and sent", async () => {
  const server = fakeServer();
  render(<App />);
  fireEvent.change(await box(), { target: { value: "My brother called. " } });
  expect(screen.queryByText("Read this first.")).toBeNull();
  act(() => voice.say("He asked about the car."));
  act(() => voice.say("I said no."));
  expect((await box()).value).toBe("My brother called. He asked about the car. I said no.");
  expect(screen.getByText("Read this first.")).toBeTruthy();
  expect(server.log()).not.toContain("POST /entries");
});

test("speech past the end of the box is cut off, and the page says so", async () => {
  fakeServer();
  render(<App />);
  fireEvent.change(await box(), { target: { value: "a".repeat(4990) } });
  act(() => voice.say("one two three four"));
  expect((await box()).value).toHaveLength(5000);
  expect(screen.getByText(/The box holds 5,000 characters/)).toBeTruthy();
});

test("there is no Send while words are still on their way into the box", async () => {
  fakeServer();
  render(<App />);
  expect(await box()).toBeTruthy();
  expect(screen.getByRole("button", { name: "Send" })).toBeTruthy();
  voice.state = "listening";
  fireEvent.change(await box(), { target: { value: "My brother" } });
  expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
});

test.each(["Send", "Skip"])("what is still being said is thrown away on %s", async (name) => {
  fakeServer();
  render(<App />);
  if (name === "Send") fireEvent.change(await box(), { target: { value: "My brother called." } });
  await box();
  voice.cancel.mockClear();
  fireEvent.click(screen.getByRole("button", { name }));
  expect(voice.cancel).toHaveBeenCalled();
});

test("on another screen the microphone is off, and the last words are in the box on the way back", async () => {
  fakeServer();
  render(<App />);
  await box();
  voice.cancel.mockClear();
  voice.stop.mockClear();
  fireEvent.click(screen.getByRole("link", { name: "Map" }));
  await waitFor(() => expect(voice.stop).toHaveBeenCalled());
  act(() => voice.say("He asked about the car."));
  fireEvent.click(screen.getByRole("link", { name: "Today" }));
  expect((await box()).value).toBe("He asked about the car.");
  expect(screen.getByText("Read this first.")).toBeTruthy();
  expect(voice.cancel).not.toHaveBeenCalled();
});

test("nothing is read aloud into an open microphone", async () => {
  fakeServer();
  const { rerender } = render(<App />);
  fireEvent.change(await box(), { target: { value: "My brother called." } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await screen.findByText(ENTRY.analysis.reflection);
  const read = () => screen.getByRole("button", { name: "Read aloud" });
  expect(read()).toHaveProperty("disabled", false);
  voice.state = "listening";
  rerender(<App />);
  expect(read()).toHaveProperty("disabled", true);
});

test("the question stays while someone talks, also when the server wakes up with another one", async () => {
  voice.state = "listening";
  let arrive = (_: Response) => {};
  const late = new Promise<Response>((resolve) => (arrive = resolve));
  fakeServer({ "GET /questions/next": () => late });
  render(<App />);
  await act(async () => arrive(Response.json(QUESTION)));
  await waitFor(() => expect(screen.queryByText("One moment...")).toBeNull());
  expect(screen.queryByLabelText(QUESTION.text)).toBeNull();
  expect(screen.getByLabelText(/^Think of one recent interaction/)).toBeTruthy();
});
