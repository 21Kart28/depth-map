// What the microphone needs and the page does not: loaded with the first tap on it.
import HearWorker from "./hear.worker?worker";
import type { Ask, Tell } from "./hearing";
import worklet from "./mic.worklet.js?url&no-inline";

let worker: Worker | null = null;
let idle: ReturnType<typeof setTimeout> | undefined;
// the model takes about 400 MB, which a phone wants back when nobody talks
const IDLE_MS = 120_000;

let listener: (what: Tell) => void = () => {};
/** One recording at a time, so one place that hears what the worker has to say. */
export function onTell(listen: (what: Tell) => void) {
  listener = listen;
}

export function ask(what: Ask) {
  clearTimeout(idle);
  if (what.do === "start") worker ??= start();
  worker?.postMessage(what, what.do === "hear" ? [what.frame.buffer] : []);
  if (what.do === "cancel") rest();
}

/** Gives the memory back. What the worker still had to read is lost. */
export function close() {
  clearTimeout(idle);
  worker?.terminate();
  worker = null;
}

function rest() {
  idle = setTimeout(close, IDLE_MS);
}

function start(): Worker {
  const made = new HearWorker();
  made.onmessage = ({ data }) => {
    if ("done" in data) rest();
    listener(data);
  };
  // its own file did not load, or it ended in a way it could not tell about
  made.onerror = ({ message }) => listener({ failed: "other", reason: message });
  return made;
}

/** Sends the sound of the microphone to onFrame, in frames of 32 ms. */
export async function connect(audio: AudioContext, stream: MediaStream, onFrame: (frame: Float32Array) => void) {
  await audio.audioWorklet.addModule(worklet);
  const node = new AudioWorkletNode(audio, "mic", { numberOfOutputs: 0 });
  node.port.onmessage = ({ data }) => onFrame(data);
  audio.createMediaStreamSource(stream).connect(node);
}
