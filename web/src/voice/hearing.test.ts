import { expect, test, vi } from "vitest";
import { Cutter, FRAME, RATE } from "./cutter";
import { DownloadError } from "./files";
import { type Ears, Hearing, type Tell } from "./hearing";
import { repeated, toText } from "./moonshine";

// a frame is filled with one number, and the number is how much it sounds like speech
const frames = (seconds: number, speech: number) =>
  Array.from({ length: Math.round((seconds * RATE) / FRAME) }, () => new Float32Array(FRAME).fill(speech));
const talking = (seconds: number) => frames(seconds, 1);
const quiet = (seconds: number) => frames(seconds, 0.01);
const detector = { speech: async (frame: Float32Array) => frame[0], reset: () => {} };
const secondsOf = (piece: Float32Array) => piece.length / RATE;

async function cut(...sound: Float32Array[][]) {
  const cutter = new Cutter(detector);
  const pieces = [];
  for (const frame of sound.flat()) pieces.push(await cutter.push(frame));
  return [...pieces, cutter.flush()].filter((piece) => piece !== null);
}

test("cuts at the first pause after four seconds", async () => {
  const pieces = await cut(talking(2), quiet(1), talking(3), quiet(1), talking(5), quiet(30), talking(1));
  expect(pieces.map((piece) => Math.round(secondsOf(piece)))).toEqual([7, 6, 2]);
});

test("after ten seconds a short pause is enough", async () => {
  const pieces = await cut(talking(6), quiet(0.3), talking(6), quiet(0.3), talking(3));
  expect(pieces.map((piece) => Math.round(secondsOf(piece)))).toEqual([13, 3]);
});

test("gives nothing for silence, nor for a click in it", async () => {
  expect(await cut(quiet(60))).toEqual([]);
  expect(await cut(quiet(5), frames(0.03, 1), quiet(5))).toEqual([]);
});

test("speech without a pause is cut where it is quietest, and nothing is lost", async () => {
  const pieces = await cut(talking(14), frames(0.2, 0.6), talking(16));
  expect(pieces.map((piece) => Math.round(secondsOf(piece)))).toEqual([14, 16]);
  const samples = pieces.reduce((sum, piece) => sum + piece.length, 0);
  expect(samples).toBe([talking(14), frames(0.2, 0.6), talking(16)].flat().length * FRAME);
});

function hearing(load?: () => Promise<Ears>) {
  const told: Tell[] = [];
  const ears: Ears = {
    cutter: new Cutter(detector),
    read: vi.fn(async (speech) => `${Math.round(secondsOf(speech))} s`),
  };
  const made = new Hearing(load ?? (async () => ears), (what) => told.push(what));
  const hear = (...sound: Float32Array[][]) => sound.flat().forEach((frame) => made.ask({ do: "hear", frame }));
  return { hearing: made, hear, told, ears };
}
const settle = () => new Promise((resolve) => setTimeout(resolve, 20));

test("tells each piece in order, and then that it is done", async () => {
  const { hearing: worker, hear, told } = hearing();
  worker.ask({ do: "start", talk: 1 });
  hear(talking(5), quiet(1), talking(8), quiet(1), talking(2));
  worker.ask({ do: "stop", talk: 1 });
  await settle();
  expect(told).toEqual([
    { text: "6 s", talk: 1 },
    { text: "9 s", talk: 1 },
    { text: "2 s", talk: 1 },
    { done: 1 },
  ]);
});

test("silence is told as nothing but done", async () => {
  const { hearing: worker, hear, told } = hearing();
  worker.ask({ do: "start", talk: 1 });
  hear(quiet(30));
  worker.ask({ do: "stop", talk: 1 });
  await settle();
  expect(told).toEqual([{ done: 1 }]);
});

test("keeps what it heard when the download fails, and reads it after the next start", async () => {
  const { ears } = hearing();
  const load = vi.fn(async () => ears).mockRejectedValueOnce(new DownloadError("404"));
  const { hearing: worker, hear, told } = hearing(load);
  worker.ask({ do: "start", talk: 1 });
  hear(talking(2));
  await settle();
  hear(talking(1));
  expect(told).toEqual([{ failed: "download", reason: "Error: 404" }]);
  expect(load).toHaveBeenCalledTimes(1);

  worker.ask({ do: "start", talk: 2 });
  hear(talking(5));
  worker.ask({ do: "stop", talk: 2 });
  await settle();
  expect(told.slice(1)).toEqual([{ text: "3 s", talk: 1 }, { text: "5 s", talk: 2 }, { done: 2 }]);
});

test("cancel drops what waits and the piece that is being read", async () => {
  const { hearing: worker, hear, told, ears } = hearing();
  worker.ask({ do: "start", talk: 1 });
  hear(talking(2));
  worker.ask({ do: "stop", talk: 1 });
  let finish = (_: string) => {};
  vi.mocked(ears.read).mockReturnValueOnce(new Promise((resolve) => (finish = resolve)));
  await settle();
  worker.ask({ do: "cancel" });
  finish("too late");
  await settle();
  expect(told).toEqual([]);
});

test("tells too little memory apart from other failures", async () => {
  for (const [failure, failed] of [
    [new RangeError("Array buffer allocation failed"), "memory"],
    [new Error("Aborted(). out of memory"), "memory"],
    [new Error("no such model"), "other"],
  ] as const) {
    const { hearing: worker, told } = hearing(() => Promise.reject(failure));
    worker.ask({ do: "start", talk: 1 });
    await settle();
    expect(told).toEqual([{ failed, reason: String(failure) }]);
  }
});

test("writes ids as text, with single bytes for what is not in the list", () => {
  const words: string[] = [];
  words[300] = "\u2581It";
  words[301] = "\u2581was";
  expect(toText([300, 301, 0xe2 + 3, 0x80 + 3, 0xa6 + 3, 32_001], words)).toBe("It was\u2026");
});

test("finds the end of a text that only repeats itself", () => {
  expect(repeated([5, 6, 7, 8, 9])).toBe(0);
  expect(repeated([4, 9, 9, 9, 9, 9, 9])).toBe(5);
  const phrase = [11, 12, 13, 14, 15, 16];
  expect(repeated([1, 2, ...phrase, ...phrase, ...phrase])).toBe(0);
  expect(repeated([1, 2, ...phrase, ...phrase, ...phrase, ...phrase])).toBe(18);
});
