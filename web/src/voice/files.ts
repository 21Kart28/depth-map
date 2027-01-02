import list from "./files.json";

export type FileName = keyof typeof list.files;
export type Files = Record<FileName, Uint8Array<ArrayBuffer>>;

// Kept in Cache Storage, because the ordinary cache of the browser dropped the largest files
// between two visits.
const SHELF = `voice-${list.version}`;
// a download that gives nothing for this long has failed
const STALLED_MS = 30_000;

/** The download did not come through. It can be tried again. */
export class DownloadError extends Error {}

/** Gives every file of the speech model, unpacked. onLoaded hears how far a download is, 0 to 1. */
export async function getFiles(onLoaded: (part: number) => void): Promise<Files> {
  const shelf = await caches.open(SHELF).catch(() => null);
  dropOldShelves();
  const names = Object.keys(list.files) as FileName[];
  const total = names.reduce((sum, name) => sum + list.files[name].bytes, 0);
  let loaded = 0;
  const read = await Promise.all(
    names.map(async (name) => {
      const count = (more: number) => (loaded += more);
      const bytes =
        (await getKept(name, shelf, count)) ??
        (await download(name, shelf, (more) => onLoaded(count(more) / total)));
      return [name, bytes];
    }),
  );
  return Object.fromEntries(read);
}

const address = (name: FileName) => `/voice/${list.version}/${name}.bin`;

async function getKept(name: FileName, shelf: Cache | null, onBytes: (count: number) => void) {
  const kept = await shelf?.match(address(name));
  if (!kept) return null;
  try {
    const bytes = await unpack(kept, list.files[name].bytes, () => {});
    onBytes(bytes.length);
    return bytes;
  } catch {
    // damaged on the disk, so it is fetched again
    await shelf?.delete(address(name));
    return null;
  }
}

async function download(name: FileName, shelf: Cache | null, onBytes: (count: number) => void) {
  const url = address(name);
  const stop = new AbortController();
  let timer = setTimeout(() => stop.abort(), STALLED_MS);
  try {
    const answer = await fetch(url, { signal: stop.signal });
    if (!answer.ok) throw new Error(`${answer.status} for ${url}`);
    // a full disk only means that the next visit downloads again
    shelf?.put(url, answer.clone()).catch(() => {});
    return await unpack(answer, list.files[name].bytes, (count) => {
      clearTimeout(timer);
      timer = setTimeout(() => stop.abort(), STALLED_MS);
      onBytes(count);
    });
  } catch (failure) {
    throw new DownloadError((failure as Error).message);
  } finally {
    clearTimeout(timer);
  }
}

// into one block of the size that is known beforehand: joining chunks would need the memory twice
async function unpack(answer: Response, size: number, onBytes: (count: number) => void) {
  const bytes = new Uint8Array(size);
  let at = 0;
  const reader = answer.body!.pipeThrough(new DecompressionStream("gzip")).getReader();
  for (let part = await reader.read(); !part.done; part = await reader.read()) {
    bytes.set(part.value, at);
    at += part.value.length;
    onBytes(part.value.length);
  }
  if (at !== size) throw new Error("A file came in short.");
  return bytes;
}

async function dropOldShelves() {
  const names = await caches.keys().catch(() => []);
  for (const name of names) if (name.startsWith("voice-") && name !== SHELF) caches.delete(name);
}
