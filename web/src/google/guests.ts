import { useSyncExternalStore } from "react";
import { savedSession } from "../session";

// Guests whose answers stayed behind when someone signed in to an account that was there before.
// Each token is the only key to those answers, so it stays here until the person has said what
// should happen to them, also over a reload and a sign-out
type Guest = { token: string; username: string; answers: number };

const KEY = "depthmap-left-behind";
const listeners = new Set<() => void>();
// the person wants to decide another time. Until the page is opened again
let isPutOff = false;

const all = (): Guest[] => JSON.parse(localStorage.getItem(KEY) ?? "[]");

function save(guests: Guest[]) {
  if (guests.length > 0) localStorage.setItem(KEY, JSON.stringify(guests));
  else localStorage.removeItem(KEY);
  for (const listener of listeners) listener();
}

// username: the account that was signed in to. Someone else with an account on this computer is
// not asked about answers that are not theirs
export function keepGuest(token: string, username: string, answers: number) {
  isPutOff = false;
  save([...all().filter((guest) => guest.token !== token), { token, username, answers }]);
}

export const dropGuest = (token: string) => save(all().filter((guest) => guest.token !== token));

export function myGuests(): Guest[] {
  const session = savedSession();
  return session?.token ? all().filter(({ username }) => username === session.username) : [];
}

export function putOff() {
  isPutOff = true;
  save(all());
}

function listen(changed: () => void) {
  listeners.add(changed);
  // answered in another tab
  window.addEventListener("storage", changed);
  return () => {
    listeners.delete(changed);
    window.removeEventListener("storage", changed);
  };
}

const count = () => (isPutOff ? 0 : myGuests().reduce((sum, { answers }) => sum + answers, 0));

export const useGuestAnswers = () => useSyncExternalStore(listen, count);
