import { type RefObject, useEffect, useLayoutEffect, useState, useSyncExternalStore } from "react";
import type { Measure } from "./names";

// the width of an element in pixels, null before the page has been laid out
export function useWidth(element: RefObject<HTMLElement | null>): number | null {
  const [width, setWidth] = useState<number | null>(null);
  useLayoutEffect(() => {
    const read = () => setWidth(element.current?.clientWidth ?? 0);
    read();
    if (typeof ResizeObserver === "undefined") return;
    const watch = new ResizeObserver(read);
    watch.observe(element.current!);
    return () => watch.disconnect();
  }, []);
  return width;
}

let isPrinting = false;

function listen(changed: () => void) {
  const print = (now: boolean) => () => {
    isPrinting = now;
    changed();
  };
  const [before, after] = [print(true), print(false)];
  window.addEventListener("beforeprint", before);
  window.addEventListener("afterprint", after);
  return () => {
    window.removeEventListener("beforeprint", before);
    window.removeEventListener("afterprint", after);
  };
}

// what is folded on the screen is open on paper, where nobody can press anything
export const usePrinting = () => useSyncExternalStore(listen, () => isPrinting);

export function useMedia(query: string): boolean {
  const list = typeof matchMedia === "undefined" ? null : matchMedia(query);
  return useSyncExternalStore(
    (changed) => {
      list?.addEventListener("change", changed);
      return () => list?.removeEventListener("change", changed);
    },
    () => list?.matches ?? false,
  );
}

export const isStill = () =>
  typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

// without a canvas to measure on, as in the tests, a width is a guess
const ruler =
  typeof CanvasRenderingContext2D === "undefined" ? null : document.createElement("canvas").getContext("2d");

// every width is asked for many times while the names find their places
const widths = new Map<string, number>();
export const measure: Measure = (text, size, weight) => {
  if (!ruler) return text.length * size * 0.52;
  const key = `${weight} ${size} ${text}`;
  const known = widths.get(key);
  if (known !== undefined) return known;
  ruler.font = `${weight} ${size}px "Instrument Sans Variable", system-ui, sans-serif`;
  const { width } = ruler.measureText(text);
  widths.set(key, width);
  return width;
};

// how long the map waits for the typeface
const PATIENCE = 1500;

// Names are measured before they are placed, so the map waits until the typeface is there. 0 while it
// waits, and up by one if the typeface comes after the map went ahead without it
let fontCount = 0;
export function useFont(): number {
  const [count, setCount] = useState(typeof document.fonts === "undefined" ? 1 : fontCount);
  useEffect(() => {
    if (count || fontCount) return setCount(Math.max(count, fontCount));
    let isGone = false;
    const show = () => {
      fontCount++;
      widths.clear();
      if (!isGone) setCount(fontCount);
    };
    const timer = setTimeout(show, PATIENCE);
    const done = () => {
      clearTimeout(timer);
      show();
    };
    document.fonts.load('600 15px "Instrument Sans Variable"').then(done, done);
    return () => {
      isGone = true;
      clearTimeout(timer);
    };
  }, []);
  return count;
}
