import { useEffect, useState } from "react";
import { getHealth } from "./api";

export const IN_DANGER =
  "In the US, call 911 if you are in danger right now, or call or text 988 at any hour.";

// mine is what writes the replies for this person; guests are told before there is a guest
export function Notice({ mine }: { mine?: string }) {
  const [forGuests, setForGuests] = useState("");
  const provider = mine ?? forGuests;

  useEffect(() => {
    // a server that is down already shows as an error where the question would be
    getHealth().then((health) => setForGuests(health.provider), () => {});
  }, []);

  return (
    <div className="notice">
      {provider === "fake" && (
        <p>
          A keyword program instead of an AI model reads your answers, so the themes are rough and
          the reflection is a placeholder.
        </p>
      )}
      {provider === "anthropic" && (
        <p>Your answer is sent to Anthropic, whose AI model writes the reply.</p>
      )}
      {provider === "local" && (
        <p>An open AI model, hosted by the person who runs this site, writes the reply.</p>
      )}
      <p>
        This is a demo, so type made-up answers only. It is not a medical device and does not
        diagnose, treat, or replace care from a licensed professional. Nobody reads answers as they
        come in. {IN_DANGER}
      </p>
    </div>
  );
}
