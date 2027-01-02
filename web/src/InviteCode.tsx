import { type FormEvent, useId, useRef, useState } from "react";
import { type Me, sendInviteCode } from "./api";
import { Recorded } from "./Recorded";
import { Section } from "./shell/Section";

function InviteForm({ onTried }: { onTried: (joined: boolean) => void }) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const id = useId();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = new FormData(event.currentTarget).get("code") as string;
    setBusy(true);
    setMessage("");
    let joined = false;
    try {
      joined = (await sendInviteCode(code)).provider !== "fake";
      if (!joined) setMessage("The code is right, but no AI model is turned on here.");
    } catch (failure) {
      setMessage((failure as Error).message);
    }
    setBusy(false);
    // after a wrong code too: there may be a new guest now, or the server knows this one no more
    onTried(joined);
  }

  return (
    <form className="account-form" onSubmit={submit}>
      <div className="field">
        <label htmlFor={id}>Invite code</label>
        <p className="hint">
          With it an AI model writes the replies to your next answers. It does not use what you
          wrote before. You do not need an account.
        </p>
        <input id={id} name="code" autoComplete="off" spellCheck={false} maxLength={200} required />
      </div>
      <button type="submit" className="outlined" disabled={busy}>
        Use the code
      </button>
      {message && (
        <p role="alert" className="error">
          {message}
        </p>
      )}
    </form>
  );
}

// offline: the keyword program answers this person, so an invite code would change something
type Props = { me: Me | null | undefined; offline: boolean; onTried: () => void };

export function InviteCode({ me, offline, onTried }: Props) {
  const [joined, setJoined] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);

  function tried(worked: boolean) {
    setJoined(worked);
    onTried();
    // the form is gone after a code that worked
    if (worked) heading.current?.focus();
  }

  return (
    <Section title="Replies from an AI model" heading={heading}>
      {/* always on the page, or a screen reader would not read out what appears in it */}
      <p role="status">{joined && me?.provider !== "fake" && "An AI model writes the replies to your answers."}</p>
      {offline && <InviteForm onTried={tried} />}
      <Recorded />
    </Section>
  );
}
