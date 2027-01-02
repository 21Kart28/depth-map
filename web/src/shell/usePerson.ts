import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { applyAction } from "../actions";
import {
  type MapAction,
  type MapResponse,
  type Me,
  type StoredEntry,
  getEntries,
  getMap,
  getMe,
  isUnknownToken,
  postMapAction,
} from "../api";
import { dropToken, saveSession, savedSession, sideOf } from "../session";

const EMPTY_MAP: MapResponse = { themes: [], emerging: [], branches: [], moments: [], links: [] };

// who this browser belongs to, and what the server has of them
export function usePerson() {
  // undefined until the server has said who this is, null for someone it stores nothing about
  const [me, setMe] = useState<Me | null>();
  // the name of an account whose token the server no longer takes
  const [signedOut, setSignedOut] = useState<string | null>(null);
  const [map, setMap] = useState<MapResponse | null>(null);
  const [mapError, setMapError] = useState<string | null>(null);
  const [entries, setEntries] = useState<StoredEntry[] | null>(null);
  // the Map without the changes that are still being saved
  const savedMap = useRef<MapResponse | null>(null);
  const saves = useRef<Promise<unknown>>(Promise.resolve());
  const unsaved = useRef(0);
  const reads = useRef(0);
  const lists = useRef(0);

  async function refresh() {
    const read = ++reads.current;
    let who: Me | null = null;
    let next = EMPTY_MAP;
    const token = savedSession()?.token;
    if (token) {
      try {
        [who, next] = await Promise.all([getMe(), getMap()]);
      } catch (failure) {
        if (!isUnknownToken(failure)) throw failure;
        dropToken(token);
      }
    }
    // a reply that a later one or a new click has overtaken would undo that click
    if (read !== reads.current || unsaved.current > 0) return;
    const session = savedSession();
    if (who && session) saveSession({ ...session, side: sideOf(who, session.side ?? "journal") });
    savedMap.current = next;
    flushSync(() => {
      setMe(who);
      setMap(next);
      setSignedOut(who ? null : (savedSession()?.username ?? null));
    });
  }

  async function readEntries() {
    const read = ++lists.current;
    const list = await getEntries();
    // a list that was asked for before the last change is out of date
    if (read === lists.current) setEntries(list);
  }

  function dropEntries(ids: string[]) {
    lists.current++;
    setEntries((now) => now && now.filter((entry) => !ids.includes(entry.id)));
  }

  // the Map changes right away and the server is told after, one change at a time, because the
  // order they arrive in is the order that counts
  async function change(action: MapAction) {
    setMapError(null);
    setMap((now) => now && applyAction(now, action));
    unsaved.current++;
    const token = savedSession()?.token;
    const isStillHere = () => savedSession()?.token === token;
    const save = saves.current.then(() => {
      // or the change would go to the Map of whoever signed in meanwhile
      if (isStillHere()) return postMapAction(action);
    });
    saves.current = save.catch(() => {});
    try {
      await save;
      if (isStillHere()) savedMap.current = savedMap.current && applyAction(savedMap.current, action);
    } catch (failure) {
      if (isStillHere()) setMapError(`That change was not saved. ${(failure as Error).message}`);
    }
    if (--unsaved.current > 0) return;
    if (isStillHere()) setMap(savedMap.current);
    refresh().catch(() => {});
  }

  // nothing of the person before stays on the page, also when their Map is still on its way
  function forget() {
    reads.current++;
    lists.current++;
    setMap(EMPTY_MAP);
    setMapError(null);
    setEntries(null);
  }

  return {
    me,
    setMe,
    signedOut,
    setSignedOut,
    map,
    mapError,
    entries,
    readEntries,
    dropEntries,
    refresh,
    change,
    forget,
  };
}
