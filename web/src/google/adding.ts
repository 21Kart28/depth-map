import { useSyncExternalStore } from "react";
import type { Return } from "./trip";

// What came back from Google for an account that wants to add it. The settings take it from here.
// Kept in memory alone, because a code is good for a few minutes
let waiting: Return | null = null;
const listeners = new Set<() => void>();

export function setAdding(next: Return | null) {
  waiting = next;
  for (const listener of listeners) listener();
}

function listen(changed: () => void) {
  listeners.add(changed);
  return () => listeners.delete(changed);
}

export const useAdding = () => useSyncExternalStore(listen, () => waiting);
