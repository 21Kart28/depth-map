import { useEffect, useState } from "react";
import { getHealth } from "./api";

export function Notice() {
  const [provider, setProvider] = useState("");

  useEffect(() => {
    // a server that is down already shows as an error where the question would be
    getHealth().then((health) => setProvider(health.provider), () => {});
  }, []);

  return (
    <div className="notice">
      {provider === "fake" && (
        <p>
          This copy runs on a keyword program instead of an AI model, so the themes are rough and
          the reflection is a placeholder.
        </p>
      )}
      {provider === "anthropic" && (
        <p>Your answer is sent to Anthropic, whose AI model writes the reply.</p>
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
