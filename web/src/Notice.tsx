import { useEffect, useState } from "react";
import { getHealth } from "./api";

// provider is who writes the replies for this person, once the server knows them
export function Notice({ provider }: { provider?: string }) {
  const [usual, setUsual] = useState("");

  useEffect(() => {
    // a server that is down already shows as an error where the question would be
    getHealth().then((health) => setUsual(health.provider), () => {});
  }, []);

  return (
    <div className="notice">
      {(provider ?? usual) === "fake" && (
        <p>
          A keyword program instead of an AI model reads your answers, so the themes are rough and
          the reflection is a placeholder.
        </p>
      )}
      {provider === "anthropic" && (
        <p>Your answer is sent to Anthropic, whose AI model writes the reply.</p>
      )}
      {!provider && usual === "anthropic" && (
        <p>Your answer may be sent to Anthropic, whose AI model then writes the reply.</p>
      )}
      {(provider ?? usual) === "local" && (
        <p>An open AI model that the person who runs this site hosts writes the reply.</p>
      )}
      <p>
        This is a demo, so type made-up answers only. It is not a medical device and does not
        diagnose, treat, or replace care from a licensed professional. Nobody reads answers as they
        come in. In the US, call 911 if you are in danger right now, or call or text 988 at any
        hour.
      </p>
    </div>
  );
}
