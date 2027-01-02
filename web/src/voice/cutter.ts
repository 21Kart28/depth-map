import type { InferenceSession, Tensor } from "onnxruntime-web";

export const RATE = 16_000;
/** samples in one frame, the size Silero takes */
export const FRAME = 512;
const SECOND = RATE / FRAME;

/** How sure it is that a frame has speech in it, 0 to 1. */
export type Detector = { speech(frame: Float32Array): Promise<number>; reset(): void };

/** Silero, which knows speech from other sound. */
export function silero(session: InferenceSession, ort: { Tensor: typeof Tensor }): Detector {
  const zero = () => new ort.Tensor("float32", new Float32Array(128), [2, 1, 64]);
  const sr = new ort.Tensor("int64", BigInt64Array.of(BigInt(RATE)), [1]);
  let h: Tensor = zero();
  let c: Tensor = zero();
  return {
    reset() {
      h = zero();
      c = zero();
    },
    async speech(frame) {
      const out = await session.run({ input: new ort.Tensor("float32", frame, [1, FRAME]), sr, h, c });
      h = out.hn;
      c = out.cn;
      return out.output.data[0] as number;
    },
  };
}

// The model was trained on pieces of 4 to 30 seconds, and repeats itself on longer ones. So speech
// is cut at the first pause after 4 seconds. Someone who talks without stopping would see no words
// for a long time, so after 10 seconds a short pause will do, and after 20 the quietest place.
const SHORTEST = Math.round(4 * SECOND);
const LONGEST = Math.round(20 * SECOND);
const PAUSE = Math.round(0.5 * SECOND);
const LONG = Math.round(10 * SECOND);
const SHORT_PAUSE = Math.round(0.2 * SECOND);
// kept from before the first word
const LEAD = 10;
// fewer frames than this are a click or a cough
const FEWEST_VOICED = 3;
// a shorter piece is filled up with silence
const LEAST_SAMPLES = 1.5 * RATE;

/** Cuts a stream of frames into pieces to read. A piece without speech in it is never given out. */
export class Cutter {
  private frames: { samples: Float32Array; speech: number }[] = [];
  private voiced = 0;
  private quiet = 0;

  constructor(private detector: Detector) {}

  async push(samples: Float32Array): Promise<Float32Array<ArrayBuffer> | null> {
    const speech = await this.detector.speech(samples);
    this.add({ samples, speech });
    if (this.voiced === 0) return null;
    const { length } = this.frames;
    if (length >= SHORTEST && this.quiet >= (length < LONG ? PAUSE : SHORT_PAUSE)) return this.flush();
    if (length < LONGEST) return null;
    const rest = this.frames.splice(this.quietest());
    const piece = this.flush();
    for (const frame of rest) this.add(frame);
    return piece;
  }

  /** What is left, when the person is done. */
  flush(): Float32Array<ArrayBuffer> | null {
    const { frames, voiced } = this;
    this.frames = [];
    this.voiced = this.quiet = 0;
    if (voiced < FEWEST_VOICED) return null;
    const piece = new Float32Array(Math.max(frames.length * FRAME, LEAST_SAMPLES));
    frames.forEach((frame, i) => piece.set(frame.samples, i * FRAME));
    return piece;
  }

  clear() {
    this.flush();
    this.detector.reset();
  }

  private add(frame: { samples: Float32Array; speech: number }) {
    this.frames.push(frame);
    if (frame.speech > 0.5) {
      this.voiced++;
      this.quiet = 0;
    } else this.quiet++;
    if (this.voiced === 0 && this.frames.length > LEAD) this.frames.shift();
  }

  // in the second half, where five frames in a row sound the least like speech
  private quietest(): number {
    let best = this.frames.length;
    let least = Infinity;
    for (let i = this.frames.length >> 1; i < this.frames.length - 2; i++) {
      const sum = this.frames.slice(i - 2, i + 3).reduce((all, frame) => all + frame.speech, 0);
      if (sum < least) [best, least] = [i, sum];
    }
    return best;
  }
}
