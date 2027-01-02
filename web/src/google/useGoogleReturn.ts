import { useEffect, useState } from "react";
import { enter, getHealth } from "../api";
import { setAdding } from "./adding";
import { useGuestAnswers } from "./guests";
import { type Code, clearReturn, readReturn } from "./trip";

export type GoogleReturn = {
  // "working" until this browser has the token, and then "none" again
  state: "none" | "working" | "failed";
  error: string | null;
  // what a guest wrote here before the sign-in, until it is moved, deleted or put off. Also after
  // a sign-in with a password
  guestAnswers: number;
};

const ASLEEP = "The server did not answer, so you are not signed in. Try again in a minute.";
const LONGEST = 90_000;
const BETWEEN = 2000;

// The free server sleeps, and wakes up in about a minute. A code works once, so the question that
// can be asked again and again goes first
async function serverIsAwake() {
  const end = Date.now() + LONGEST;
  for (;;) {
    try {
      await Promise.race([
        getHealth(),
        new Promise((_, reject) => setTimeout(reject, end - Date.now())),
      ]);
      return;
    } catch {
      if (Date.now() + BETWEEN >= end) throw new Error(ASLEEP);
      await new Promise((resolve) => setTimeout(resolve, BETWEEN));
    }
  }
}

async function signIn({ code, verifier }: Code) {
  await serverIsAwake();
  await enter("/sessions/google", { code, verifier });
}

// the way back from Google. For the top of the page, once
export function useGoogleReturn(): GoogleReturn {
  const [state, setState] = useState<GoogleReturn["state"]>(() => {
    const back = readReturn();
    return back && "code" in back && back.purpose === "sign in" ? "working" : "none";
  });
  const [error, setError] = useState<string | null>(null);

  function fail(message: string) {
    setError(message);
    setState("failed");
  }

  useEffect(() => {
    const back = readReturn();
    if (!back) return;
    clearReturn();
    if (back.purpose === "add") {
      // the settings ask for the password, or say what went wrong
      setAdding(back);
      location.hash = "settings";
    } else if ("error" in back) {
      fail(back.error);
    } else {
      signIn(back).then(
        () => setState("none"),
        (failure: Error) => fail(failure.message),
      );
    }
  }, []);

  return { state, error, guestAnswers: useGuestAnswers() };
}
