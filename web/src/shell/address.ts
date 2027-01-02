import { useEffect, useRef, useSyncExternalStore } from "react";

// the list in the sidebar. A phone has room for four at the bottom, so the summary opens from the
// Map there
export const SCREENS = [
  { id: "today", name: "Today" },
  { id: "map", name: "Map" },
  { id: "answers", name: "Answers" },
  { id: "summary", name: "Summary" },
  { id: "settings", name: "Settings" },
] as const;

// someone who answers for their therapist. Their map is in Sharing, as the therapist gets it
export const CLIENT_SCREENS = [
  { id: "today", name: "Today" },
  { id: "answers", name: "Answers" },
  { id: "sharing", name: "Sharing" },
] as const;

export const SETTINGS = { id: "settings", name: "Settings" } as const;

export type Screen = (typeof SCREENS | typeof CLIENT_SCREENS)[number]["id"];

// the address after the #, which changes when a link or the back button is used
export const useHash = () => useSyncExternalStore(listen, () => location.hash.slice(1));

function listen(changed: () => void) {
  window.addEventListener("hashchange", changed);
  return () => window.removeEventListener("hashchange", changed);
}

// "#answers/e12" is the screen with the answers and the one that is open in it. The first of the
// screens also shows for an address that is none of them
export function useAddress<Id extends Screen>(screens: readonly { id: Id }[]): { screen: Id; item: string | null } {
  const [first, item = null] = useHash().split("/");
  return { screen: (screens.find(({ id }) => id === first) ?? screens[0]).id, item };
}

export const go = (address: string) => {
  location.hash = address;
};

// the back button does not lead to the address before this one
export const goInstead = (address: string) => location.replace(`#${address}`);

export const TITLE = "title";

export const focusTitle = () => document.getElementById(TITLE)?.focus({ preventScroll: true });

// a new screen starts at its top, with the focus on its name. The first one leaves both alone
export function useArrival(name: string) {
  const here = useRef<string | null>(null);
  useEffect(() => {
    document.title = `${name}, Depth Map`;
    const isFirst = here.current === null;
    if (here.current === name) return;
    here.current = name;
    if (isFirst) return;
    window.scrollTo(0, 0);
    // a reply that just came in has taken the focus already
    if (!document.querySelector("main")?.contains(document.activeElement)) focusTitle();
  }, [name]);
}
