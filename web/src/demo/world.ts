import type { ClientPage, ClientRow, DemoPeople, MySharing, Question, StoredEntry } from "../api";
import saved from "./snapshot.json";

// what one client has on their own pages
export type Mine = { sharing: MySharing; entries: StoredEntry[]; question: Question | null };

// the demo as this visitor sees it. The ids are the ones in the saved file, also once the server
// has answered
export type World = {
  therapist: string;
  // the client's name for each of their shares
  names: Record<string, string>;
  pages: Record<string, ClientPage>;
  // the clients who stopped sharing, whom the therapist's list still names
  stopped: ClientRow[];
  mine: Record<string, Mine>;
};

type Saved = World & { now: string; clients: ClientRow[] };

const DAY = 86_400_000;
const dayOf = (time: number) => Math.floor(time / DAY);

// The saved file is from a fixed day. The server dates a new set back from now in the same way: the
// answers by their time, and the sessions by the day
export function worldAt(now: number): World {
  const then = Date.parse(saved.now);
  const later = now - then;
  const days = dayOf(now) - dayOf(then);
  const moved = JSON.parse(JSON.stringify(saved), (_, value) => {
    if (typeof value !== "string") return value;
    if (/^\d{4}-\d\d-\d\dT[\d:.]+Z$/.test(value)) return new Date(Date.parse(value) + later).toISOString();
    if (/^\d{4}-\d\d-\d\d$/.test(value)) return new Date(Date.parse(value) + days * DAY).toISOString().slice(0, 10);
    return value;
  }) as Omit<Saved, "names">;
  const names = Object.fromEntries(moved.clients.map((row) => [row.share_id, row.name]));
  return { therapist: moved.therapist, names, pages: moved.pages, stopped: [], mine: moved.mine };
}

// the ids that the server has with a prefix in front. What a visitor wrote has an id of its own
const known = new Set([
  ...Object.keys(saved.pages),
  ...Object.values(saved.mine).flatMap((mine) => mine.entries.map((entry) => entry.id)),
]);

const named = (prefix: string) => (part: string) => (known.has(part) ? prefix + part : part);

export const pathFor = ({ prefix }: DemoPeople, path: string) => path.split("/").map(named(prefix)).join("/");

export const bodyFor = ({ prefix }: DemoPeople, body?: object) =>
  body &&
  Object.fromEntries(
    Object.entries(body).map(([name, value]) => [name, name === "entry_id" ? named(prefix)(value) : value]),
  );

// the prefix is 32 random characters, so it is in no text
export const without = <T>({ prefix }: DemoPeople, reply: T): T =>
  reply === undefined ? reply : JSON.parse(JSON.stringify(reply).replaceAll(prefix, ""));

// the server's times are a few seconds from the page's own, and with them its version. A page that is
// the same otherwise is kept, so that nothing on the screen is drawn again
const bare = (page: object) =>
  JSON.stringify(page, (key, value) => (key === "version" ? undefined : value)).replace(/(\d{4}-\d\d-\d\d)T[\d:.]+(Z|\+00:00)/g, "$1");
export const newer = <T extends object>(before: T, after: T): T => (bare(before) === bare(after) ? before : after);

export const rowOf = (page: ClientPage): ClientRow => ({
  share_id: page.share_id,
  name: page.name,
  made_up: page.made_up,
  last_session_on: page.last_session_on,
  next_session_on: page.next_session_on,
  answers: page.answers.length,
  new_answers: page.brief.new.length,
  state: page.answers.length ? "sharing" : "nothing_shared",
  stopped_on: null,
  version: page.version,
});

// what is left of one on the therapist's list
export const stoppedRow = (page: ClientPage, stopped_on: string): ClientRow => ({
  ...rowOf(page),
  last_session_on: null,
  next_session_on: null,
  answers: 0,
  new_answers: 0,
  state: "stopped",
  stopped_on,
  version: null,
});
