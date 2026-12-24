import { useEffect, useState } from "react";
import { getHealth } from "./api";

export function About() {
  const [provider, setProvider] = useState("");

  useEffect(() => {
    // a server that is down already shows as an error where the question would be
    getHealth().then((health) => setProvider(health.provider), () => {});
  }, []);

  return (
    <header>
      <h1>Depth Map</h1>
      <p>
        Depth Map asks you one question at a time about something specific. Answer in a few
        sentences and it replies with the themes it found, a short reflection and a follow-up
        question. A theme that keeps coming back over a couple of weeks shows up in the Map at the
        bottom of the page.
      </p>
      {provider === "fake" && (
        <p>
          This copy runs on a keyword program instead of an AI model, so the themes are rough and
          the reflection is a placeholder.
        </p>
      )}
      {provider === "anthropic" && (
        <p>Your answer is sent to Anthropic, whose AI model writes the reply.</p>
      )}
      <p className="note">
        This is a demo, so type made-up answers only. It is not a medical device and does not
        diagnose, treat, or replace care from a licensed professional. Nobody reads answers as they
        come in. In the US, call 911 if you are in danger right now, or call or text 988 at any
        hour.
      </p>
      <details>
        <summary>What is stored</summary>
        <ul>
          <li>
            Your answer, the question, the time, the reply, and the result of an automatic check
            for signs that someone may be in danger. They go into a database in the US, and
            so does any feedback you send.
          </li>
          <li>
            A random ID in your browser, which is how the page finds your entries again. There is
            no login, so anyone who has that ID can read them.
          </li>
          <li>
            The page does not ask for your name or email. The companies that host it (Vercel,
            Render and Neon) may log your IP address.
          </li>
          <li>
            The person who runs this site can read every answer, and counts how many browsers have
            answered and how many answers there are.
          </li>
          <li>
            There is no delete button yet. Clearing this site's data in your browser removes the
            ID, but the answers stay in the database.
          </li>
        </ul>
      </details>
    </header>
  );
}
