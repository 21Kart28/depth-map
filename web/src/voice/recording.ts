import type { Tell } from "./hearing";
import { stopReading } from "./reading";

export type State = "off" | "starting" | "listening" | "finishing";
export type View = { state: State; seconds: number; loaded: number | null; error: string | null };

const RATE = 16_000;
// at a usual pace this is about 4,000 letters, and the box holds 5,000
export const LONGEST_SECONDS = 300;
const SAMPLES_A_LEVEL = RATE / 20;

const TYPE = "You can still type.";
export const WORDS = {
  unsupported: `This browser cannot turn speech into text. ${TYPE}`,
  refused: `The microphone is blocked for this page. You can allow it in the settings of your browser. ${TYPE}`,
  missing: `No microphone was found. ${TYPE}`,
  taken: `The microphone could not be started. Another program may be using it. ${TYPE}`,
  muted: "No sound is coming from the microphone. It may be muted.",
  gone: "The microphone stopped by itself. What you said before that is kept.",
  left: "The microphone stopped when you left this page. What you said is kept.",
  nothing: "No words came through. You can tap the microphone and try again, or type.",
  limit: "That was 5 minutes, the most for one recording. What you said is kept. Tap the microphone to go on.",
  unreachable: `The voice part of this page did not load. Tap the microphone to try again. ${TYPE}`,
  download: `The voice files did not download. What you said is kept until you leave this page. Tap the microphone to try again. ${TYPE}`,
  memory: `This device does not have enough free memory to turn speech into text. What you said last is lost. ${TYPE}`,
  other: `Something went wrong, and what you said last is lost. Tap the microphone to try again. ${TYPE}`,
};

export function isSupported(): boolean {
  return (
    !!navigator.mediaDevices?.getUserMedia &&
    [globalThis.AudioWorkletNode, globalThis.Worker, globalThis.WebAssembly, globalThis.DecompressionStream].every(Boolean)
  );
}

const loadEngine = () => import("./engine");

/** One microphone, from the tap to the text. */
export class Recording {
  view: View = { state: "off", seconds: 0, loaded: null, error: null };
  levels: number[] = [];
  private talk = 0;
  // what belongs to a recording up to this one is thrown away
  private cancelled = 0;
  private engine: Awaited<ReturnType<typeof loadEngine>> | null = null;
  private audio: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private samples = 0;
  private loudest = 0;
  private sum = 0;
  private hasText = false;

  constructor(
    private show: (view: View) => void,
    private onText: (text: string) => void,
  ) {}

  start = async () => {
    if (this.view.state !== "off") return;
    stopReading();
    const talk = ++this.talk;
    const isOver = () => talk !== this.talk || this.view.state === "off";
    this.levels = [];
    this.samples = this.loudest = this.sum = 0;
    this.hasText = false;
    this.set({ state: "starting", seconds: 0, loaded: null, error: null });
    if (!isSupported()) return this.fail("unsupported");
    // Safari gives sound only to a context that was made in the tap itself
    const audio = (this.audio = new AudioContext());
    const engine = loadEngine();
    engine.catch(() => {});
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
    } catch (failure) {
      if (!isOver()) this.fail(whyNoMicrophone(failure));
      return;
    }
    if (isOver()) return silence(stream);
    this.stream = stream;
    try {
      this.engine = await engine;
    } catch {
      if (!isOver()) this.fail("unreachable");
      return;
    }
    if (isOver()) return;
    this.engine.onTell(this.hearTell);
    // the model starts to load now, and what is said until it is there waits in the worker
    this.engine.ask({ do: "start", talk });
    try {
      await this.engine.connect(audio, stream, (frame) => !isOver() && this.hear(frame));
    } catch {
      if (!isOver()) this.fail("taken");
      return;
    }
    stream.getAudioTracks()[0].onended = () => !isOver() && this.stop("gone");
    // a phone call takes the microphone away
    audio.onstatechange = () => !isOver() && this.view.state === "listening" && audio.state !== "running" && this.stop("gone");
    await audio.resume();
  };

  stop = (why?: keyof typeof WORDS) => {
    const error = why ? WORDS[why] : this.view.error;
    const { state } = this.view;
    if (state !== "starting" && state !== "listening") return;
    this.release();
    this.set({ state: state === "listening" ? "finishing" : "off", error });
    this.engine?.ask({ do: "stop", talk: this.talk });
  };

  // also when it is off: speech that waits for a second download goes too
  cancel = () => {
    this.cancelled = this.talk;
    this.release();
    this.engine?.ask({ do: "cancel" });
    if (this.view.state !== "off" || this.view.error) this.set({ state: "off", error: null });
  };

  leave = () => {
    if (document.hidden && this.view.state === "listening") this.stop("left");
  };

  private hear(frame: Float32Array) {
    if (this.view.state === "starting") {
      if (document.hidden) return this.stop("left");
      this.set({ state: "listening" });
    }
    if (this.view.state !== "listening") return;
    for (const sample of frame) {
      this.sum += sample * sample;
      this.loudest = Math.max(this.loudest, Math.abs(sample));
      if (++this.samples % SAMPLES_A_LEVEL > 0) continue;
      this.levels.push(loudness(Math.sqrt(this.sum / SAMPLES_A_LEVEL)));
      this.sum = 0;
    }
    this.engine!.ask({ do: "hear", frame });
    const seconds = Math.floor(this.samples / RATE);
    if (seconds === this.view.seconds) return;
    const { error } = this.view;
    if (this.loudest === 0 && seconds >= 4) this.set({ seconds, error: WORDS.muted });
    else this.set({ seconds, error: error === WORDS.muted ? null : error });
    if (seconds >= LONGEST_SECONDS) this.stop("limit");
  }

  private hearTell = (what: Tell) => {
    if ("text" in what) {
      if (what.talk <= this.cancelled) return;
      this.hasText = true;
      this.onText(what.text);
    } else if ("done" in what) {
      if (what.done !== this.talk || this.view.state !== "finishing") return;
      this.set({ state: "off", loaded: null, error: this.view.error ?? (this.hasText ? null : WORDS.nothing) });
    } else if ("loaded" in what) {
      // a percent at a time is enough to draw
      const loaded = what.loaded === null ? null : Math.floor(what.loaded * 100) / 100;
      if (this.view.state !== "off" && loaded !== this.view.loaded) this.set({ loaded });
    } else {
      // the worker keeps what it heard only for a second try at the download
      if (what.failed !== "download") this.engine!.close();
      if (this.view.state !== "off") this.fail(what.failed);
    }
  };

  private fail(why: keyof typeof WORDS) {
    this.release();
    this.set({ state: "off", loaded: null, error: WORDS[why] });
  }

  private release() {
    if (this.stream) silence(this.stream);
    this.audio?.close().catch(() => {});
    this.stream = this.audio = null;
  }

  private set(change: Partial<View>) {
    this.view = { ...this.view, ...change };
    this.show(this.view);
  }
}

function silence(stream: MediaStream) {
  for (const track of stream.getTracks()) track.stop();
}

function whyNoMicrophone(failure: unknown): keyof typeof WORDS {
  const { name } = failure as DOMException;
  if (name === "NotAllowedError" || name === "SecurityError") return "refused";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "missing";
  return "taken";
}

// quiet speech is about -40 dB, loud speech about -15
function loudness(amplitude: number): number {
  const decibels = 20 * Math.log10(amplitude + 1e-6);
  return Math.min(1, Math.max(0, (decibels + 52) / 42));
}
