import { useEffect, useState } from "react";

// A voice that is not on the device would send the text to whoever made the browser.
function localVoice(): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis?.getVoices() ?? [];
  const mine = voices.filter((voice) => voice.localService && /^en\b/i.test(voice.lang));
  return mine.find((voice) => voice.default) ?? mine[0] ?? null;
}

/** False while the device has no English voice of its own. Browsers list their voices late. */
export function useLocalVoice(): boolean {
  const [has, setHas] = useState(() => localVoice() !== null);
  useEffect(() => {
    const look = () => setHas(localVoice() !== null);
    look();
    window.speechSynthesis?.addEventListener?.("voiceschanged", look);
    return () => window.speechSynthesis?.removeEventListener?.("voiceschanged", look);
  }, []);
  return has;
}

let stop: (() => void) | null = null;

/** Reads a text to its end, or until stopReading(). Does nothing without a voice on the device. */
export async function readAloud(text: string): Promise<void> {
  stopReading();
  const voice = localVoice();
  if (!voice) return;
  let stopped = false;
  const over = new Promise<void>((resolve) => {
    stop = () => {
      stopped = true;
      resolve();
    };
  });
  const leave = () => document.hidden && stopReading();
  document.addEventListener("visibilitychange", leave);
  // one at a time, because some browsers go silent in a long text
  for (const sentence of sentences(text)) {
    await Promise.race([say(sentence, voice), over]);
    if (stopped) break;
  }
  document.removeEventListener("visibilitychange", leave);
  // once it was stopped, a later text may have started
  if (!stopped) stop = null;
}

export function stopReading() {
  if (!stop) return;
  stop();
  stop = null;
  window.speechSynthesis.cancel();
}

function say(sentence: string, voice: SpeechSynthesisVoice): Promise<void> {
  return new Promise((resolve) => {
    const speech = new SpeechSynthesisUtterance(sentence);
    speech.voice = voice;
    speech.lang = voice.lang;
    speech.onend = speech.onerror = () => resolve();
    window.speechSynthesis.speak(speech);
  });
}

export function sentences(text: string): string[] {
  const found = text.match(/\S.*?(?:[.?!]+["”’)]*(?=\s|$)|$)/gm) ?? [];
  return found.map((sentence) => sentence.trim()).filter(Boolean);
}
