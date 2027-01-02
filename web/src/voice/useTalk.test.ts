import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { fakeDevices, hide } from "./fakes";
import { readAloud } from "./reading";
import { WORDS } from "./recording";
import { useTalk } from "./useTalk";

let devices: ReturnType<typeof fakeDevices>;
beforeEach(() => {
  vi.resetModules();
  devices = fakeDevices();
});
afterEach(async () => {
  await hide(false);
  vi.unstubAllGlobals();
});

async function open() {
  const onText = vi.fn();
  const { result, unmount } = renderHook(() => useTalk({ onText }));
  const talk = () => result.current;
  return { talk, onText, unmount, start: () => act(async () => talk().start()) };
}

async function listening() {
  const page = await open();
  await page.start();
  await waitFor(() => expect(devices.orders()).toHaveLength(1));
  await devices.say(1);
  expect(page.talk().state).toBe("listening");
  return page;
}

test("asks for nothing before the tap", async () => {
  const { talk } = await open();
  expect(talk()).toMatchObject({ state: "off", seconds: 0, loaded: null, error: null, supported: true });
  expect(devices.getUserMedia).not.toHaveBeenCalled();
  expect(devices.workers).toHaveLength(0);
});

test("starting stops a text that is being read aloud", async () => {
  const { start } = await open();
  const cancel = vi.fn();
  vi.stubGlobal("SpeechSynthesisUtterance", class {});
  const voice = { lang: "en-US", localService: true };
  vi.stubGlobal("speechSynthesis", { getVoices: () => [voice], speak: () => {}, cancel });
  readAloud("One.");
  await start();
  expect(cancel).toHaveBeenCalled();
});

test("records while the model downloads, and reads it when the person is done", async () => {
  const { talk, onText } = await listening();
  await devices.tell({ loaded: 0.456 });
  await devices.say(2);
  expect(talk()).toMatchObject({ state: "listening", loaded: 0.45, seconds: 3 });
  // 20 levels a second
  expect(talk().levels()).toHaveLength(60);

  await act(async () => talk().stop());
  expect(talk().state).toBe("finishing");
  expect(devices.track.stop).toHaveBeenCalled();
  expect(devices.orders()).toEqual([{ do: "start", talk: 1 }, { do: "stop", talk: 1 }]);

  await devices.tell({ loaded: null });
  await devices.tell({ text: "I said it was fine.", talk: 1 });
  expect(talk()).toMatchObject({ state: "finishing", loaded: null });
  await devices.tell({ done: 1 });
  expect(talk().state).toBe("off");
  expect(onText.mock.calls).toEqual([["I said it was fine."]]);
});

test("silence does not end a recording", async () => {
  const { talk } = await listening();
  await devices.say(120, 0.0001);
  expect(talk()).toMatchObject({ state: "listening", error: null, seconds: 120 });
  expect(devices.orders()).toHaveLength(1);
});

test("a recording without a word in it leaves the box as it was, and says so", async () => {
  const { talk, onText } = await listening();
  await act(async () => talk().stop());
  await devices.tell({ done: 1 });
  expect(talk()).toMatchObject({ state: "off", error: WORDS.nothing });
  expect(onText).not.toHaveBeenCalled();
});

test("cancel throws away speech that is not text yet", async () => {
  const { talk, onText } = await listening();
  await act(async () => talk().cancel());
  expect(talk().state).toBe("off");
  expect(devices.track.stop).toHaveBeenCalled();
  expect(devices.orders().at(-1)).toEqual({ do: "cancel" });
  await devices.tell({ text: "too late", talk: 1 });
  expect(onText).not.toHaveBeenCalled();

  await act(async () => talk().start());
  await devices.say(1);
  await devices.tell({ text: "the next one", talk: 2 });
  expect(onText.mock.calls).toEqual([["the next one"]]);
});

test("cancel and the end of the page reach speech that is being written down", async () => {
  const { talk, onText, unmount } = await listening();
  await act(async () => talk().stop());
  unmount();
  await devices.tell({ text: "too late", talk: 1 });
  expect(onText).not.toHaveBeenCalled();
});

test("leaving the tab stops the microphone and keeps what was said", async () => {
  const { talk, onText } = await listening();
  await hide(true);
  expect(talk()).toMatchObject({ state: "finishing", error: WORDS.left });
  expect(devices.track.stop).toHaveBeenCalled();
  await devices.tell({ text: "kept", talk: 1 });
  await devices.tell({ done: 1 });
  expect(talk()).toMatchObject({ state: "off", error: WORDS.left });
  expect(onText).toHaveBeenCalledWith("kept");
});

test("does not start to listen in a tab that was left", async () => {
  const { talk, start } = await open();
  await start();
  await waitFor(() => expect(devices.orders()).toHaveLength(1));
  await hide(true);
  await devices.say(1);
  expect(talk().state).toBe("off");
  expect(devices.track.stop).toHaveBeenCalled();
});

test("stops at five minutes and says so", async () => {
  const { talk } = await listening();
  await devices.say(300);
  expect(talk()).toMatchObject({ state: "finishing", seconds: 300, error: WORDS.limit });
  expect(devices.orders().at(-1)).toEqual({ do: "stop", talk: 1 });
});

test.each([
  ["NotAllowedError", WORDS.refused],
  ["NotFoundError", WORDS.missing],
  ["NotReadableError", WORDS.taken],
])("says what is wrong with the microphone: %s", async (name, words) => {
  devices.getUserMedia.mockRejectedValueOnce(new DOMException("", name));
  const { talk, start } = await open();
  await start();
  expect(talk()).toMatchObject({ state: "off", error: words });
  expect(devices.workers).toHaveLength(0);
  // the next tap asks again, the page does not by itself
  expect(devices.getUserMedia).toHaveBeenCalledTimes(1);
  await start();
  expect(talk()).toMatchObject({ state: "starting", error: null });
});

test("a browser without a microphone for pages is told so, and typing goes on", async () => {
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: undefined });
  const { talk, start } = await open();
  expect(talk().supported).toBe(false);
  await start();
  expect(talk()).toMatchObject({ state: "off", error: WORDS.unsupported });
});

test("stopping before the microphone is allowed turns it off as soon as it is", async () => {
  let allow = (_: unknown) => {};
  devices.getUserMedia.mockReturnValueOnce(new Promise<never>((resolve) => (allow = resolve as typeof allow)));
  const { talk, start } = await open();
  await start();
  await act(async () => talk().stop());
  expect(talk().state).toBe("off");
  const track = { stop: vi.fn() };
  await act(async () => allow({ getTracks: () => [track] }));
  expect(track.stop).toHaveBeenCalled();
  expect(devices.workers).toHaveLength(0);
});

test("after a download that failed the next tap tries again with the same worker", async () => {
  const { talk, onText, start } = await listening();
  await devices.tell({ failed: "download", reason: "" });
  expect(talk()).toMatchObject({ state: "off", error: WORDS.download });
  expect(devices.track.stop).toHaveBeenCalled();
  expect(devices.workers[0].terminate).not.toHaveBeenCalled();

  await start();
  expect(talk()).toMatchObject({ state: "starting", error: null });
  await devices.say(1);
  // what was said before the failure is read too
  await devices.tell({ text: "the first try", talk: 1 });
  await devices.tell({ text: "the second", talk: 2 });
  expect(onText.mock.calls).toEqual([["the first try"], ["the second"]]);
});

test("cancel also reaches speech that waits for a second try", async () => {
  const { talk } = await listening();
  await devices.tell({ failed: "download", reason: "" });
  await act(async () => talk().cancel());
  expect(devices.orders().at(-1)).toEqual({ do: "cancel" });
  expect(talk().error).toBeNull();
});

test("gives the memory back when there was too little of it", async () => {
  const { talk } = await listening();
  await devices.tell({ failed: "memory", reason: "RangeError" });
  expect(talk()).toMatchObject({ state: "off", error: WORDS.memory });
  expect(devices.workers[0].terminate).toHaveBeenCalled();
});

test("says so while a muted microphone gives no sound", async () => {
  const { talk, start } = await open();
  await start();
  await waitFor(() => expect(devices.orders()).toHaveLength(1));
  await devices.say(5, 0);
  expect(talk()).toMatchObject({ state: "listening", error: WORDS.muted });
  await devices.say(1);
  expect(talk()).toMatchObject({ state: "listening", error: null });
});

test("a microphone that is pulled out ends the recording and keeps it", async () => {
  const { talk } = await listening();
  await act(async () => devices.track.onended!());
  expect(talk()).toMatchObject({ state: "finishing", error: WORDS.gone });
});
