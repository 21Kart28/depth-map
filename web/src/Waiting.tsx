import { useEffect, useState } from "react";
import { Linked } from "./Linked";
import { IN_DANGER } from "./Notice";

type Props = { what: "load" | "answer" | "question"; awake: boolean };

// awake: the server has answered once since the page was opened
export function Waiting({ what, awake }: Props) {
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 4000);
    return () => clearTimeout(timer);
  }, []);

  if (!slow) return <p>{what === "answer" ? "Reading your answer..." : "One moment..."}</p>;
  if (what === "question") return <p>Still waiting for the next question.</p>;
  if (what === "load") {
    return <p>The server is waking up, which can take a minute. You can already write and send.</p>;
  }
  return (
    <>
      <p>
        {awake ? "Still working on the reply." : "The server is waking up, which can take a minute."}
      </p>
      <p>
        <Linked text={IN_DANGER} />
      </p>
    </>
  );
}
