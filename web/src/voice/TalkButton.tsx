import { useEffect } from "react";
import { LONGEST_SECONDS, WORDS } from "./recording";
import type { Talk } from "./useTalk";

const USED = "depthmap-voice-used";
const PRIVATE =
  "Your voice becomes text on this device. The recording is not saved or sent. People near you can hear you.";

const SAID = {
  off: "",
  starting: "Starting the microphone.",
  listening: "Listening. Pauses are fine.",
  finishing: "Writing down the last words.",
};

type Props = { talk: Talk; disabled?: boolean };

/** The round microphone button, and the words that go with it: in a row that wraps they take a line of their own. */
export function TalkButton({ talk, disabled }: Props) {
  const { state, seconds, loaded, error, supported } = talk;
  const isOn = state === "starting" || state === "listening";

  useEffect(() => {
    if (state === "listening") localStorage.setItem(USED, "1");
  }, [state]);

  return (
    <>
      <button
        type="button"
        className="talk-button"
        aria-label={isOn ? "Done with the microphone" : "Microphone"}
        aria-pressed={isOn}
        disabled={!supported || (disabled && state === "off")}
        // not disabled then, or the keyboard would lose its place
        aria-disabled={state === "finishing"}
        onClick={isOn ? talk.stop : talk.start}
      >
        {isOn ? (
          <>
            <span className="talk-stop" />
            Done
          </>
        ) : (
          <Microphone />
        )}
      </button>
      {state !== "off" && (
        // a screen reader hears the state below, and not every second
        <span className="talk-state" aria-hidden="true">
          {state === "listening" ? `Listening, ${clock(seconds)}` : SAID[state]}
        </span>
      )}
      <div className="talk-words">
        {error && <p className="talk-error">{error}</p>}
        {!supported && !error && <p>{WORDS.unsupported}</p>}
        {loaded !== null && state !== "off" && (
          <p>{`Getting the voice files, ${Math.round(loaded * 100)}%. What you say is kept until they are here.`}</p>
        )}
        {state === "listening" && aside(seconds) && <p>{aside(seconds)}</p>}
        {isOn && <p>{PRIVATE}</p>}
        {state === "starting" && !localStorage.getItem(USED) && (
          <p>English only. The first time, it downloads 26 MB.</p>
        )}
      </div>
      <p role="status" className="talk-said">
        {error ?? (state === "off" && seconds > 0 ? "The microphone is off." : SAID[state])}
      </p>
    </>
  );
}

function aside(seconds: number): string | null {
  if (seconds >= LONGEST_SECONDS - 30) return "One recording can last 5 minutes. After that you can tap the microphone again.";
  return seconds >= 60 ? "Still recording. Take your time." : null;
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;

function Microphone() {
  return (
    <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" />
    </svg>
  );
}
