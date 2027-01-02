import { useEffect, useState } from "react";
import { IN_DANGER } from "./crisis";
import { Linked } from "./Linked";

type Props = { what: "load" | "answer" | "question" | "account"; awake?: boolean };

const WAKING = "The server is waking up, which can take a minute.";

// awake: the server has answered once since the page was opened
export function Waiting({ what, awake = false }: Props) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(timer);
  }, []);

  if (!slow) return <p>{what === "answer" ? "Reading your answer..." : "One moment..."}</p>;
  if (what === "question") return <p>Still waiting for the next question.</p>;
  if (what === "account") return <p>The server may be waking up, which can take a minute.</p>;
  if (what === "load") return <p>{WAKING} You can already write and send.</p>;
  return (
    <>
      <p>{awake ? "Still working on the reply." : WAKING}</p>
      <p>
        <Linked text={IN_DANGER} />
      </p>
    </>
  );
}
