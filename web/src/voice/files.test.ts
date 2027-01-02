// @vitest-environment node
import { beforeEach, expect, test, vi } from "vitest";
import { DownloadError, getFiles } from "./files";
import list from "./files.json";

vi.mock("./files.json", () => ({
  default: {
    version: "new",
    files: { runtime: { bytes: 4 }, pauses: { bytes: 4 }, encoder: { bytes: 4 }, decoder: { bytes: 4 }, words: { bytes: 4 } },
  },
}));

let shelves: Map<string, Map<string, Response>>;
let answer: (url: string) => Response;
const fetched = vi.fn(async (url: string) => answer(url));

const packed = (text: string) =>
  new Response(new Blob([text]).stream().pipeThrough(new CompressionStream("gzip")));

beforeEach(() => {
  shelves = new Map([["voice-old", new Map()], ["someone-else", new Map()]]);
  fetched.mockClear();
  answer = () => packed("text");
  vi.stubGlobal("fetch", fetched);
  vi.stubGlobal("caches", {
    keys: async () => [...shelves.keys()],
    delete: async (name: string) => shelves.delete(name),
    open: async (name: string) => {
      const shelf = shelves.get(name) ?? new Map<string, Response>();
      shelves.set(name, shelf);
      return {
        match: async (url: string) => shelf.get(url)?.clone(),
        put: async (url: string, kept: Response) => void shelf.set(url, new Response(await kept.arrayBuffer())),
        delete: async (url: string) => shelf.delete(url),
      };
    },
  });
});

const allKept = (count = 5) => vi.waitFor(() => expect(shelves.get("voice-new")?.size).toBe(count));

test("downloads once, tells how far it is, and drops the files of an older version", async () => {
  const loaded: number[] = [];
  const files = await getFiles((part) => loaded.push(part));
  expect(new TextDecoder().decode(files.words)).toBe("text");
  expect(loaded).toEqual([0.2, 0.4, 0.6, 0.8, 1]);
  expect(fetched).toHaveBeenCalledWith(`/voice/${list.version}/words.bin`, expect.anything());
  expect([...shelves.keys()]).toEqual(["someone-else", "voice-new"]);

  loaded.length = 0;
  await allKept();
  await getFiles((part) => loaded.push(part));
  expect(fetched).toHaveBeenCalledTimes(5);
  expect(loaded).toEqual([]);
});

test("a download that fails can be tried again, and fetches only what is missing", async () => {
  answer = (url) => (url.includes("decoder") ? new Response("", { status: 404 }) : packed("text"));
  await expect(getFiles(() => {})).rejects.toThrow(DownloadError);
  answer = () => packed("text");
  await allKept(4);
  await getFiles(() => {});
  expect(fetched).toHaveBeenCalledTimes(6);
});

test("a file that came in short is a failed download", async () => {
  answer = () => packed("te");
  await expect(getFiles(() => {})).rejects.toThrow(DownloadError);
});

test("a damaged file on the disk is fetched again", async () => {
  await getFiles(() => {});
  await allKept();
  shelves.get("voice-new")!.set("/voice/new/words.bin", new Response("not gzip"));
  await getFiles(() => {});
  expect(fetched).toHaveBeenCalledTimes(6);
});

test("works where the browser keeps nothing", async () => {
  vi.stubGlobal("caches", { open: () => Promise.reject(new Error("private")), keys: () => Promise.reject(new Error("private")) });
  expect(Object.keys(await getFiles(() => {}))).toHaveLength(5);
});
