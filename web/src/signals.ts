// for what happens deep in the page and matters at its top
type Signal = "signed out" | "clients changed";

const all = new EventTarget();

export const tell = (signal: Signal) => void all.dispatchEvent(new Event(signal));

// gives the way to stop listening, for an effect to return
export function listen(signal: Signal, then: () => void): () => void {
  all.addEventListener(signal, then);
  return () => all.removeEventListener(signal, then);
}
