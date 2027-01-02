import { useEffect, useRef, useState } from "react";
import { Recording, type State, isSupported } from "./recording";

export type Talk = {
  state: State;
  /** how long the person has been talking */
  seconds: number;
  /** 0 to 1 while the speech model downloads, else null */
  loaded: number | null;
  error: string | null;
  supported: boolean;
  /** loudness 0 to 1, oldest first, 20 a second */
  levels: () => number[];
  start(): void;
  /** Turns the microphone off. What was said is still turned into text. */
  stop(): void;
  /** Turns the microphone off and throws away what is not text yet. */
  cancel(): void;
};

/** Turns speech into text on this device. Nothing is asked or downloaded before start(). */
export function useTalk({ onText }: { onText: (text: string) => void }): Talk {
  const give = useRef(onText);
  give.current = onText;
  const [{ recording, commands }] = useState(() => {
    const made = new Recording(
      (view) => setView(view),
      (text) => give.current(text),
    );
    return {
      recording: made,
      commands: {
        supported: isSupported(),
        levels: () => made.levels,
        start: () => void made.start(),
        stop: () => made.stop(),
        cancel: made.cancel,
      },
    };
  });
  const [view, setView] = useState(recording.view);

  useEffect(() => {
    document.addEventListener("visibilitychange", recording.leave);
    return () => {
      document.removeEventListener("visibilitychange", recording.leave);
      recording.cancel();
    };
  }, [recording]);

  return { ...view, ...commands };
}
