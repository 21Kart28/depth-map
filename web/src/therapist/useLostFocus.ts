import { useEffect, useRef } from "react";

// A button that is gone after it was pressed takes the focus with it. When `now` has changed and
// nothing has the focus, it goes on to what `next` finds
export function useLostFocus(now: unknown, next: () => HTMLElement | null | undefined) {
  const before = useRef(now);
  useEffect(() => {
    if (before.current === now) return;
    before.current = now;
    if (document.activeElement === document.body) next()?.focus({ preventScroll: true });
  }, [now]);
}
