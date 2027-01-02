import { act } from "@testing-library/react";
import { vi } from "vitest";
import type { Ask, Tell } from "./hearing";

/** The devices the voice code needs, for tests: a microphone, its sound, and the worker that reads it. */
export function fakeDevices() {
  const asked: Ask[] = [];
  const track = { stop: vi.fn(), onended: null as (() => void) | null };
  const stream = { getTracks: () => [track], getAudioTracks: () => [track] };
  const getUserMedia = vi.fn(async () => stream);
  let node: { port: { onmessage: ((event: { data: Float32Array }) => void) | null } };
  let worker: FakeWorker | null = null;
  const workers: FakeWorker[] = [];

  class FakeWorker {
    onmessage: ((event: { data: Tell }) => void) | null = null;
    onerror: ((event: { message: string }) => void) | null = null;
    terminate = vi.fn();
    constructor() {
      worker = this;
      workers.push(this);
    }
    postMessage(what: Ask) {
      asked.push(what);
    }
  }
  class FakeAudio {
    state = "running";
    onstatechange = null;
    audioWorklet = { addModule: async () => {} };
    resume = async () => {};
    close = async () => {};
    createMediaStreamSource = () => ({ connect: () => {} });
  }
  class FakeNode {
    port = { onmessage: null };
    constructor() {
      node = this;
    }
  }
  vi.stubGlobal("Worker", FakeWorker);
  vi.stubGlobal("AudioContext", FakeAudio);
  vi.stubGlobal("AudioWorkletNode", FakeNode);
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } });

  return {
    asked,
    workers,
    track,
    getUserMedia,
    /** what the page asked the worker to do, without the sound */
    orders: () => asked.filter((what) => what.do !== "hear"),
    /** plays so many seconds of sound into the microphone */
    say: (seconds: number, loud = 0.1) =>
      act(async () => {
        const frames = Math.round((seconds * 16_000) / 512);
        for (let i = 0; i < frames; i++) node.port.onmessage?.({ data: new Float32Array(512).fill(loud) });
      }),
    tell: (what: Tell) => act(async () => worker!.onmessage!({ data: what })),
  };
}

export function hide(hidden: boolean) {
  Object.defineProperty(document, "hidden", { configurable: true, value: hidden });
  return act(async () => void document.dispatchEvent(new Event("visibilitychange")));
}
