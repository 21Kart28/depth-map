import { useEffect, useState } from "react";
import { type MySharing, askAsMe, clientCalls } from "./api";
import { CodeForm } from "./client/CodeForm";
import { endedBy } from "./client/entries";

// sharing: what the page has read already. Someone without answers comes here without it
type Props = { sharing?: MySharing };

// an account that nobody invited yet, or a client who shares with nobody any more
export function NoTherapist({ sharing }: Props) {
  const [read, setRead] = useState<MySharing | null>(null);
  useEffect(() => {
    // the page says enough without it
    if (!sharing) clientCalls(askAsMe).getSharing().then(setRead, () => {});
  }, [sharing]);
  const ended = (sharing ?? read)?.ended.at(-1);
  return (
    <div className="empty">
      {ended && <p>{endedBy(ended)}</p>}
      <p>No therapist is connected to this account. Open the link your therapist gave you, or type the code.</p>
      <CodeForm />
      <p>
        <a href="#demo/as/maya/">See how it works, with made-up people</a>
      </p>
    </div>
  );
}
