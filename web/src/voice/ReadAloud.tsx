import { useEffect, useRef, useState } from "react";
import { readAloud, stopReading, useLocalVoice } from "./reading";

type Props = { text: string; disabled?: boolean };

/** A button that reads a text with a voice of the device. Nothing at all where there is none. */
export function ReadAloud({ text, disabled }: Props) {
  const [reading, setReading] = useState(false);
  const isReading = useRef(false);
  const hasVoice = useLocalVoice();

  useEffect(() => () => void (isReading.current && stopReading()), [text]);

  if (!hasVoice) return null;

  async function read() {
    isReading.current = true;
    setReading(true);
    await readAloud(text);
    isReading.current = false;
    setReading(false);
  }

  return (
    <button
      type="button"
      className="read-aloud"
      disabled={disabled && !reading}
      onClick={() => (reading ? stopReading() : read())}
    >
      {reading ? "Stop reading" : "Read aloud"}
    </button>
  );
}
