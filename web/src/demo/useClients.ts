import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ApiError,
  type ClientPage,
  type ClientRow,
  type Typed,
  askAsMe,
  isUnknownToken,
  therapistCalls,
} from "../api";
import { listen, tell } from "../signals";
import { useDemo } from "./useWorld";
import { rowOf } from "./world";

// the same two for a therapist's own account and for the made-up one of the demo

function useCalls() {
  const demo = useDemo();
  const ask = demo ? demo.askAs(demo.world.therapist) : askAsMe;
  return useMemo(() => therapistCalls(ask), [ask]);
}

function told(failure: unknown): string {
  if (isUnknownToken(failure)) tell("signed out");
  return (failure as Error).message;
}

export function useClients(): { clients: ClientRow[] | null; error: string | null; retry: () => void } {
  const demo = useDemo();
  const calls = useCalls();
  const [clients, setClients] = useState<ClientRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const read = useCallback(() => {
    setError(null);
    calls.getClients().then(setClients, (failure) => setError(told(failure)));
  }, [calls]);

  const isDemo = demo !== null;
  useEffect(() => {
    if (isDemo) return;
    read();
    // a client can have accepted or answered while the therapist was in another window
    const again = () => void (document.visibilityState === "visible" && read());
    document.addEventListener("visibilitychange", again);
    const stop = listen("clients changed", read);
    return () => {
      document.removeEventListener("visibilitychange", again);
      stop();
    };
  }, [isDemo, read]);

  const rows = useMemo(
    () => demo && [...Object.values(demo.world.pages).map(rowOf), ...demo.world.stopped],
    [demo?.world.pages, demo?.world.stopped],
  );
  return { clients: rows ?? clients, error, retry: read };
}

// how often an open page looks whether its client changed something on it, or stopped sharing
const EVERY = 10_000;
export const GONE = "This client no longer shares with you.";

type Opened = {
  page: ClientPage | null;
  error: string | null;
  retry: () => void;
  onSession: (dates: Typed) => Promise<void>;
  onAgreed: (agreed: string | null) => Promise<void>;
  // stops getting the answers. Where to go from there is for the page to say
  onEnd: () => Promise<void>;
};

export function useClientPage(share: string): Opened {
  const demo = useDemo();
  const calls = useCalls();
  const [own, setOwn] = useState<ClientPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  // a page that comes in after another client was opened is not shown
  const open = useRef(share);
  open.current = share;
  const setPage = demo?.setPage;
  const dropPage = demo?.dropPage;
  const round = demo?.round;

  const read = useCallback(() => {
    setError(null);
    calls.getClient(share).then(
      (page) => {
        if (setPage) setPage(share, page);
        else if (open.current === share) setOwn(page);
      },
      (failure) => {
        // the demo has the page already. It is gone when the client stopped before the page was loaded
        if (!dropPage) {
          if (open.current === share) setError(told(failure));
        } else if (failure instanceof ApiError && failure.status === 404) dropPage(share, "client");
      },
    );
  }, [calls, share, setPage, dropPage]);

  // each time a client is opened, so that the log the client reads is right, in the demo too
  useEffect(read, [read, round]);

  // What a client takes back is off the screen soon after, and not only when the page is opened
  // again. Neither the list nor an open page that reads what changed is a new line in the client's log
  const isOpen = own !== null;
  const version = useRef<string | null>(null);
  version.current = own?.version ?? null;
  useEffect(() => {
    if (!isOpen) return;
    async function look() {
      const row = (await calls.getClients()).find((each) => each.share_id === share);
      if (open.current !== share || row?.version === version.current) return;
      tell("clients changed");
      if (!row || row.state === "stopped") {
        setOwn(null);
        setError(GONE);
        return;
      }
      const page = await calls.getClient(share, true);
      if (open.current === share) setOwn(page);
    }
    const timer = setInterval(() => {
      // without a connection the next try is the one that counts
      if (document.visibilityState === "visible") look().catch(() => {});
    }, EVERY);
    return () => clearInterval(timer);
  }, [isOpen, calls, share]);

  async function save(typed: Typed) {
    try {
      const sessions = await calls.putClient(share, typed);
      if (demo) demo.setSessions(share, sessions);
      else {
        setOwn((page) => page && page.share_id === share ? { ...page, ...sessions } : page);
        tell("clients changed");
      }
    } catch (failure) {
      throw new Error(told(failure));
    }
  }

  async function end() {
    try {
      await calls.deleteClient(share);
    } catch (failure) {
      throw new Error(told(failure));
    }
    if (demo) demo.dropPage(share, "therapist");
    else tell("clients changed");
  }

  const page = demo ? (demo.world.pages[share] ?? null) : own?.share_id === share ? own : null;
  return { page, error, retry: read, onSession: save, onAgreed: (agreed) => save({ agreed }), onEnd: end };
}
