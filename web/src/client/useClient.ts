import { useEffect, useMemo, useRef, useState } from "react";
import {
  type AgendaReply,
  ApiError,
  type Ask,
  type ClientPage,
  type CrisisHelp,
  type Entry,
  type SafeResponse,
  type Share,
  type StoredEntry,
  clientCalls,
  isSafeResponse,
  isUnknownToken,
} from "../api";
import type { Mine } from "../demo/world";
import { MAX_LETTERS } from "../shell/useJournal";
import { useTalk } from "../voice";

export type Client = ReturnType<typeof useClient>;

// what was just sent, and whether the client said that they keep it
export type Sent = { reply: Entry | SafeResponse; isKept: boolean };
// what came of the line for the session. hadOne: there was another line before it
export type Line = AgendaReply & { hadOne: boolean };

type Props = {
  ask: Ask;
  // null until the server has answered. The demo has it from the start
  mine: Mine | null;
  setMine: (change: (mine: Mine) => Mine) => void;
  // the first time, when there is nothing yet to change
  onRead?: (mine: Mine) => void;
  // with the page as the therapist gets it from now on, or null when they get none any more
  onShared?: (share: string, page: ClientPage | null) => void;
  onSignedOut: () => void;
};

const newest = (shares: Share[]) => shares.at(-1);

// everything a client does for their therapist. It lives above the screens, so that nothing is lost
// on the way from one to the next
export function useClient({ ask, mine, setMine, onRead, onShared, onSignedOut }: Props) {
  const calls = useMemo(() => clientCalls(ask), [ask]);
  const [answer, setAnswer] = useState("");
  // the box has words that were spoken, which the person should read before they save them
  const [isSpoken, setIsSpoken] = useState(false);
  const [sent, setSent] = useState<Sent | null>(null);
  const [line, setLine] = useState<Line | null>(null);
  // read what a therapist will see, which comes before the first line for a session
  const [isTold, setTold] = useState(false);
  const [busy, setBusy] = useState<"answer" | "question" | "change" | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [help, setHelp] = useState<CrisisHelp | null>(null);
  const skipped = useRef<string[]>([]);
  const talk = useTalk({
    onText: (text) => {
      setAnswer((typed) => [typed.trimEnd(), text.trim()].filter(Boolean).join(" ").slice(0, MAX_LETTERS));
      setIsSpoken(true);
    },
  });

  const shares = mine?.sharing.shares ?? [];
  const share = newest(shares);

  // the words for a failure, which also says when the server no longer takes the token
  function told(failure: unknown): string {
    if (failure instanceof ApiError && failure.help) setHelp(failure.help);
    if (isUnknownToken(failure)) onSignedOut();
    return (failure as Error).message;
  }

  async function read() {
    setLoadError(null);
    try {
      const [sharing, entries, question] = await Promise.all([
        calls.getSharing(),
        calls.getEntries(),
        mine?.question ?? calls.getNextQuestion([]),
      ]);
      if (mine) setMine((now) => ({ ...now, sharing, entries }));
      else onRead!({ sharing, entries, question });
    } catch (failure) {
      const words = told(failure);
      if (!mine) setLoadError(words);
    }
  }

  useEffect(() => void read(), [ask]);

  const readEntries = async () => {
    const entries = await calls.getEntries();
    setMine((now) => ({ ...now, entries }));
  };

  async function getQuestion() {
    const question = await calls.getNextQuestion(skipped.current);
    // the server had only passed over questions left, so they all count again
    if (skipped.current.includes(question.id)) skipped.current = [];
    setMine((now) => ({ ...now, question }));
  }

  // the therapist's page as it is now, for the preview and for the demo's other side
  const readPage = (id: string) => calls.getPreview(id).then((page) => onShared?.(id, page));

  async function run(what: "answer" | "question" | "change", step: () => Promise<void>) {
    setBusy(what);
    setError(null);
    setHelp(null);
    try {
      await step();
    } catch (failure) {
      const words = told(failure);
      const isUnsaid = what === "answer" && !words.includes("box");
      setError(isUnsaid ? `${words} Your text is still in the box.` : words);
    } finally {
      setBusy(null);
    }
  }

  function send() {
    talk.cancel();
    const question = mine?.question;
    if (!question || busy || !answer.trim()) return;
    return run("answer", async () => {
      const reply = await calls.postEntry(question.id, answer);
      setSent({ reply, isKept: false });
      setLine(null);
      setAnswer("");
      setIsSpoken(false);
      setMine((now) => ({
        ...now,
        question: null,
        entries: isSafeResponse(reply) ? now.entries : [stored(reply, question.text, answer), ...now.entries],
      }));
      // these can fail on their own. The answer is saved by now
      await Promise.allSettled([getQuestion(), readEntries(), calls.getSharing().then(setSharing)]);
    });
  }

  function next() {
    setSent(null);
    setError(null);
    setHelp(null);
    if (!mine?.question) return run("question", getQuestion);
  }

  function skip() {
    if (mine?.question) skipped.current.push(mine.question.id);
    setAnswer("");
    setIsSpoken(false);
    return run("question", getQuestion);
  }

  const setSharing = (sharing: Mine["sharing"]) => setMine((now) => ({ ...now, sharing }));

  function setShare(changed: Share) {
    setMine((now) => ({
      ...now,
      sharing: {
        ...now.sharing,
        shares: now.sharing.shares.map((each) => (each.id === changed.id ? changed : each)),
      },
    }));
    readPage(changed.id).catch(() => {});
  }

  // true when it worked
  async function change(step: () => Promise<void>): Promise<boolean> {
    let worked = false;
    await run("change", async () => {
      await step();
      worked = true;
    });
    return worked;
  }

  // also: themes on it that are not shared yet, which are shared first
  async function release(entryId: string, isSeen: boolean, also: string[] = []) {
    const worked = await change(async () => {
      if (also.length) setShare(await calls.putThemes(share!.id, [...share!.themes, ...also]));
      setShare(await calls.putRelease(share!.id, entryId, isSeen));
    });
    if (worked) setKept(entryId, !isSeen);
    return worked;
  }

  const setKept = (entryId: string, isKept: boolean) =>
    setSent((now) => (now && !isSafeResponse(now.reply) && now.reply.id === entryId ? { ...now, isKept } : now));

  // The client's own themes for an answer, or null for the ones that were found. isSeen: the therapist
  // gets it with them, which the server does only when it is asked to
  const sort = (entryId: string, themes: string[] | null, isSeen = false, also: string[] = []) =>
    change(async () => {
      const sharing = await calls.putSort(entryId, themes);
      setMine((now) => ({
        ...now,
        sharing,
        entries: now.entries.map((entry) => (entry.id === entryId ? { ...entry, own_themes: themes } : entry)),
      }));
      const changed = newest(sharing.shares);
      if (!changed) return;
      if (!isSeen || changed.shown.includes(entryId)) return void readPage(changed.id).catch(() => {});
      if (also.length) setShare(await calls.putThemes(changed.id, [...changed.themes, ...also]));
      setShare(await calls.putRelease(changed.id, entryId, true));
      setKept(entryId, false);
    });

  const setThemes = (themes: string[]) => change(async () => setShare(await calls.putThemes(share!.id, themes)));

  // null when the server could not be asked. Then error has the words
  async function sendLine(text: string | null) {
    if (!share) return null;
    try {
      setError(null);
      setHelp(null);
      setLine(null);
      const reply = await calls.putAgenda(share.id, text);
      const { agenda, agenda_at, unsent_agenda_at } = reply;
      setShare({ ...share, agenda, agenda_at, unsent_agenda_at });
      setLine({ ...reply, hadOne: share.agenda !== null });
      if (reply.reason === "flagged") readEntries().catch(() => {});
      return reply;
    } catch (failure) {
      setError(told(failure));
      return null;
    }
  }

  const stop = () =>
    change(async () => {
      await calls.deleteShare(share!.id);
      onShared?.(share!.id, null);
      setSharing(await calls.getSharing());
    });

  const remove = (entryId: string) =>
    change(async () => {
      await calls.deleteEntry(entryId);
      await Promise.all([readEntries(), calls.getSharing().then(setSharing)]);
      // someone who stopped sharing still has their answers, and no page to read again
      if (share) readPage(share.id).catch(() => {});
    });

  return {
    mine,
    share,
    answer,
    setAnswer,
    isSpoken,
    talk,
    sent,
    line,
    isTold,
    setTold: () => setTold(true),
    busy,
    error,
    help,
    loadError,
    retry: read,
    clear: () => {
      setError(null);
      setHelp(null);
    },
    send,
    next,
    skip,
    release,
    keep: (entryId: string) => setKept(entryId, true),
    sort,
    dropLine: () => setLine(null),
    setThemes,
    sendLine,
    stop,
    remove,
    readLog: () => calls.getSharing().then(setSharing),
    getPreview: calls.getPreview,
  };
}

// an answer that was just saved, as the list has it
const stored = (entry: Entry, question_text: string, response: string): StoredEntry => ({
  ...entry,
  question_text,
  response,
  follow_up_to: null,
});
