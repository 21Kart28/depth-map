// Turns speech into text away from the page's own thread. The speech comes in as frames of sound,
// and nothing but text goes out.
import * as ort from "onnxruntime-web/wasm";
import glue from "onnxruntime-web/ort-wasm-simd-threaded.mjs?url&no-inline";
import { Cutter, silero } from "./cutter";
import { getFiles } from "./files";
import { type Ask, type Ears, Hearing, type Tell } from "./hearing";
import { moonshine } from "./moonshine";

const tell = (what: Tell) => postMessage(what);

async function load(): Promise<Ears> {
  const files = await getFiles((loaded) => tell({ loaded }));
  ort.env.wasm.wasmPaths = { mjs: glue };
  ort.env.wasm.wasmBinary = files.runtime;
  // more threads need two more security headers, and four of them only saved a third of the time
  ort.env.wasm.numThreads = 1;
  const pauses = await open(files.pauses);
  free(files.runtime);
  ort.env.wasm.wasmBinary = undefined;
  const encoder = await open(files.encoder);
  const decoder = await open(files.decoder);
  const words = JSON.parse(new TextDecoder().decode(files.words));
  tell({ loaded: null });
  return { cutter: new Cutter(silero(pauses, ort)), read: moonshine(encoder, decoder, words, ort) };
}

async function open(file: Uint8Array) {
  const session = await ort.InferenceSession.create(file);
  free(file);
  return session;
}

// The runtime has its own copy by now. The browser would throw this one away later, and a phone
// may not have that much room. Older browsers cannot do it by hand.
function free(file: Uint8Array) {
  (file.buffer as { transfer?(size: number): void }).transfer?.(0);
}

const hearing = new Hearing(load, tell);
self.onmessage = ({ data }: MessageEvent<Ask>) => hearing.ask(data);
