import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { type Ask, type ClientPage, type Sessions, call, isUnknownToken } from "../api";
import { forgetPeople, livePeople, tokenOf } from "./people";
import { type Mine, bodyFor, newer, pathFor, stoppedRow, without, worldAt } from "./world";

// a server that is awake answers in less than this
const SLOW = 1500;

export type Demo = ReturnType<typeof useWorld>;

// The demo is on the screen at once, from a file built into the page. The server is asked for a set
// of made-up people in the background, and takes over without anything moving
export function useWorld() {
  const [world, setWorld] = useState(() => worldAt(Date.now()));
  // the visitor changed something, and the server has not woken up for it yet
  const [isStarting, setStarting] = useState(false);
  // goes up when the day of this set is over, and everything starts again
  const [round, setRound] = useState(0);
  const waiting = useRef(0);

  useEffect(() => {
    livePeople().catch(() => {});
  }, [round]);

  // the ask function of one of the people stays the same one, so it can be in an effect
  const asks = useRef(new Map<string, Ask>());
  const askAs = useCallback((who: string): Ask => {
    const before = asks.current.get(who);
    if (before) return before;
    const ask: Ask = async <T,>(path: string, method = "GET", body?: object): Promise<T> => {
      const isChange = method !== "GET";
      if (isChange) waiting.current++;
      const timer = isChange ? setTimeout(() => setStarting(true), SLOW) : undefined;
      try {
        const people = await livePeople();
        return without(people, await call<T>(pathFor(people, path), method, bodyFor(people, body), tokenOf(people, who)));
      } catch (failure) {
        if (!isUnknownToken(failure)) throw failure;
        forgetPeople();
        setWorld(worldAt(Date.now()));
        setRound((count) => count + 1);
        throw new Error("This demo was a day old, so it has started again. Try that once more.");
      } finally {
        clearTimeout(timer);
        if (isChange && --waiting.current === 0) setStarting(false);
      }
    };
    asks.current.set(who, ask);
    return ask;
  }, []);

  const setPage = useCallback((share: string, page: ClientPage) => {
    setWorld((now) => ({ ...now, pages: { ...now.pages, [share]: newer(now.pages[share], page) } }));
  }, []);

  const setMine = useCallback((name: string, change: (mine: Mine) => Mine) => {
    setWorld((now) => ({ ...now, mine: { ...now.mine, [name]: change(now.mine[name]) } }));
  }, []);

  // what the therapist typed is on the client's pages too
  const setSessions = useCallback((share: string, sessions: Sessions) => {
    setWorld((now) => {
      const name = now.names[share];
      const { brief, ...typed } = sessions;
      const { sharing } = now.mine[name];
      const shares = sharing.shares.map((each) => (each.id === share ? { ...each, ...typed } : each));
      return {
        ...now,
        pages: { ...now.pages, [share]: { ...now.pages[share], ...sessions } },
        mine: { ...now.mine, [name]: { ...now.mine[name], sharing: { ...sharing, shares } } },
      };
    });
  }, []);

  // The page of someone who is no longer connected. Only when the client did it, the therapist's list
  // says so, and only when the therapist did it, the client's pages say so
  const dropPage = useCallback((share: string, by: "client" | "therapist") => {
    setWorld((now) => {
      const { [share]: page, ...pages } = now.pages;
      if (!page) return now;
      const at = new Date().toISOString();
      if (by === "client") return { ...now, pages, stopped: [...now.stopped, stoppedRow(page, at)] };
      const name = now.names[share];
      const ended = [{ therapist: now.therapist, ended_at: at }];
      const sharing = { ...now.mine[name].sharing, shares: [], ended };
      return { ...now, pages, mine: { ...now.mine, [name]: { ...now.mine[name], sharing } } };
    });
  }, []);

  return useMemo(
    () => ({ world, isStarting, round, askAs, setPage, setMine, setSessions, dropPage }),
    [world, isStarting, round, askAs, setPage, setMine, setSessions, dropPage],
  );
}

export const DemoContext = createContext<Demo | null>(null);

// null for a real account
export const useDemo = () => useContext(DemoContext);
