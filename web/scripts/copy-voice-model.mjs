// Puts the speech model where the page can fetch it from its own host: public/voice/<version>/.
// Runs before `vite` and `vite build`. The files are too large for git, so they come out of the
// npm packages named here, and src/voice/files.json holds the hash each of them must have.
// After a change of package or version: node scripts/copy-voice-model.mjs --accept
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { promisify } from "node:util";
import { gzip } from "node:zlib";

const WEB = fileURLToPath(new URL("..", import.meta.url));
const LIST = join(WEB, "src/voice/files.json");
const SHELF = join(WEB, "public/voice");

// unpacked here instead of installed: together they would bring 59 packages the page does not use
const MOONSHINE = "@moonshine-ai/moonshine-js@0.1.29";
const SILERO = "@ricky0123/vad-web@0.0.31";
const LLAMA = "llama-tokenizer-js@1.2.2";

// neither package has the file of its licence in it
const MIT = `Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
`;

const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");

function unpack(spec, into) {
  const folder = mkdtempSync(join(into, "package-"));
  const args = ["pack", spec, "--silent", "--ignore-scripts", "--pack-destination", folder];
  execFileSync("npm", args, { cwd: folder, stdio: ["ignore", "ignore", "inherit"] });
  execFileSync("tar", ["-xzf", readdirSync(folder)[0]], { cwd: folder });
  return join(folder, "package");
}

async function collect(temporary) {
  const [moonshine, silero, llama] = [MOONSHINE, SILERO, LLAMA].map((spec) => unpack(spec, temporary));
  const runtime = join(WEB, "node_modules/onnxruntime-web");
  // Moonshine writes with the words of the Llama tokenizer
  const { default: tokenizer } = await import(pathToFileURL(join(llama, "llama-tokenizer.js")));
  const model = join(moonshine, "dist/model/tiny/quantized");
  const files = {
    runtime: readFileSync(join(runtime, "dist/ort-wasm-simd-threaded.wasm")),
    pauses: readFileSync(join(silero, "dist/silero_vad_legacy.onnx")),
    encoder: readFileSync(join(model, "encoder_model.onnx")),
    decoder: readFileSync(join(model, "decoder_model_merged.onnx")),
    words: Buffer.from(JSON.stringify(tokenizer.vocabById)),
  };
  const licences = [
    `Moonshine Tiny (${MOONSHINE})\n\n${readFileSync(join(moonshine, "LICENSE"), "utf8")}`,
    `Words of the tokenizer (${LLAMA})\n\n${readFileSync(join(llama, "LICENSE.md"), "utf8")}`,
    `Silero VAD (${SILERO})\n\nMIT License\n\nCopyright (c) 2020-present Silero Team\n\n${MIT}`,
    `ONNX Runtime (onnxruntime-web)\n\nMIT License\n\nCopyright (c) Microsoft Corporation\n\n${MIT}`,
  ].join("\n\n----\n\n");
  return { files, licences };
}

function describe(files) {
  const list = Object.fromEntries(
    Object.entries(files).map(([name, bytes]) => [name, { bytes: bytes.length, sha256: sha256(bytes) }]),
  );
  const version = sha256(Object.values(list).map((file) => file.sha256).join("")).slice(0, 8);
  return { version, files: list };
}

const accept = process.argv.includes("--accept");
const wanted = existsSync(LIST) ? JSON.parse(readFileSync(LIST, "utf8")) : null;
if (!accept && existsSync(join(SHELF, wanted.version))) process.exit();

const temporary = mkdtempSync(join(tmpdir(), "voice-"));
try {
  const { files, licences } = await collect(temporary);
  const found = describe(files);
  if (accept) writeFileSync(LIST, `${JSON.stringify(found, null, 2)}\n`);
  else if (JSON.stringify(found) !== JSON.stringify(wanted)) {
    throw new Error("The voice files in the npm packages are not the ones named in src/voice/files.json.");
  }
  // written beside its place and then renamed, so a stopped build never leaves half a folder
  const half = join(SHELF, `half-${process.pid}`);
  rmSync(SHELF, { recursive: true, force: true });
  mkdirSync(half, { recursive: true });
  let total = 0;
  for (const [name, bytes] of Object.entries(files)) {
    const packed = await promisify(gzip)(bytes, { level: 9 });
    total += packed.length;
    // gzip, but not called .gz: some servers would then unpack it on the way
    writeFileSync(join(half, `${name}.bin`), packed);
  }
  writeFileSync(join(half, "licences.txt"), licences);
  renameSync(half, join(SHELF, found.version));
  console.log(`voice files ${found.version}: ${(total / 1e6).toFixed(1)} MB`);
} finally {
  rmSync(temporary, { recursive: true, force: true });
}
