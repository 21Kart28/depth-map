import type { InferenceSession, Tensor } from "onnxruntime-web";
import { RATE } from "./cutter";

const START = 1;
const END = 2;
const LAYERS = 6;
const HEADS = 8;
const HEAD_SIZE = 36;
// Against a model that does not stop. The makers allow 6.5, which cut off the end of what fast
// speakers said.
const MOST_A_SECOND = 12;
// the ids 3 to 258 stand for single bytes, and the ids from 32000 for no text at all
const FIRST_BYTE = 3;
const FIRST_WORD = 259;

/** Moonshine Tiny: speech at 16 kHz in, English text out. */
export function moonshine(
  encoder: InferenceSession,
  decoder: InferenceSession,
  words: string[],
  ort: { Tensor: typeof Tensor },
) {
  return async function read(speech: Float32Array<ArrayBuffer>): Promise<string> {
    const { last_hidden_state: hidden } = await encoder.run({
      input_values: new ort.Tensor("float32", speech, [1, speech.length]),
    });
    const past: Record<string, Tensor> = {};
    for (let layer = 0; layer < LAYERS; layer++) {
      for (const part of ["decoder.key", "decoder.value", "encoder.key", "encoder.value"]) {
        const empty = new ort.Tensor("float32", new Float32Array(0), [0, HEADS, 1, HEAD_SIZE]);
        past[`past_key_values.${layer}.${part}`] = empty;
      }
    }
    const ids: number[] = [];
    const most = Math.max(16, Math.ceil((speech.length / RATE) * MOST_A_SECOND));
    while (ids.length < most) {
      const out = await decoder.run({
        input_ids: new ort.Tensor("int64", BigInt64Array.of(BigInt(ids.at(-1) ?? START)), [1, 1]),
        encoder_hidden_states: hidden,
        use_cache_branch: new ort.Tensor("bool", [ids.length > 0], [1]),
        ...past,
      });
      const next = largest(out.logits.data as Float32Array);
      if (next === END) break;
      for (const name of decoder.outputNames) {
        if (!name.startsWith("present.")) continue;
        // the encoder's half comes out of the first step and never changes
        if (ids.length > 0 && name.includes(".encoder.")) continue;
        past[name.replace("present", "past_key_values")] = out[name];
      }
      ids.push(next);
      const again = repeated(ids);
      if (again > 0) {
        ids.length -= again;
        break;
      }
    }
    return toText(ids, words);
  };
}

function largest(scores: Float32Array): number {
  let best = 0;
  for (let i = 1; i < scores.length; i++) if (scores[i] > scores[best]) best = i;
  return best;
}

/** How many ids at the end only say the same thing again, as a stuck model does. */
export function repeated(ids: number[]): number {
  for (let size = 1; size <= 30; size++) {
    const times = size <= 4 ? 6 : 4;
    const end = ids.slice(-size * times);
    if (end.length < size * times) return 0;
    if (end.every((id, i) => i < size || id === end[i - size])) return size * (times - 1);
  }
  return 0;
}

export function toText(ids: number[], words: string[]): string {
  const bytes: number[] = [];
  const coder = new TextEncoder();
  for (const id of ids) {
    if (id >= FIRST_WORD) bytes.push(...coder.encode(words[id] ?? ""));
    else if (id >= FIRST_BYTE) bytes.push(id - FIRST_BYTE);
  }
  return new TextDecoder().decode(new Uint8Array(bytes)).replaceAll("\u2581", " ").trim();
}
