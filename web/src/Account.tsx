import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { type Credentials, type Me, newAccount, sendInviteCode, signIn } from "./api";
import { answers } from "./kinds";

// sharing: real accounts can share with a therapist here, so a new one can be a therapist's
type FormProps = { isNew?: boolean; sharing?: boolean; name?: string; onDone: () => void };

export function AccountForm({ isNew = false, sharing = false, name, onDone }: FormProps) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [visible, setVisible] = useState(false);
  const [therapist, setTherapist] = useState(false);
  const id = useId();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    // read from the form itself, because a password manager can fill it in without a key press
    const typed = Object.fromEntries(new FormData(form)) as Credentials;
    setBusy(true);
    setError("");
    try {
      await (isNew ? newAccount(therapist ? { ...typed, therapist } : typed) : signIn(typed));
      onDone();
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
      form.querySelector<HTMLElement>("[name=password]")!.focus({ preventScroll: true });
    }
  }

  return (
    <form className="account-form" onSubmit={submit}>
      <label htmlFor={`${id}-name`}>Name</label>
      <input
        id={`${id}-name`}
        name="username"
        defaultValue={name}
        autoComplete="username"
        autoCapitalize="none"
        spellCheck={false}
        // the server's own rule. A person signing in is told that no account has the name
        pattern={isNew ? "[A-Za-z0-9_\\-]{3,30}" : undefined}
        title={isNew ? "3 to 30 letters, digits, - or _" : undefined}
        maxLength={30}
        required
      />
      <label htmlFor={`${id}-password`}>Password</label>
      <input
        id={`${id}-password`}
        name="password"
        type={visible ? "text" : "password"}
        autoComplete={isNew ? "new-password" : "current-password"}
        minLength={isNew ? 15 : undefined}
        maxLength={200}
        required
      />
      <button type="button" className="text" onClick={() => setVisible(!visible)}>
        {visible ? "Hide password" : "Show password"}
      </button>
      {isNew && (
        <p className="hint">
          At least 15 characters, for example a few words in a row. Keep it somewhere safe: this
          page never asks for your email, so there is no password reset.
        </p>
      )}
      {isNew && sharing && (
        <label className="tick">
          <input type="checkbox" checked={therapist} onChange={() => setTherapist(!therapist)} />
          <span>
            This account is for a therapist{" "}
            <span className="note">It has no journal. It reads what patients share with it.</span>
          </span>
        </label>
      )}
      <button type="submit" disabled={busy}>
        {isNew ? "Make the account" : "Sign in"}
      </button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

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
      <p className="hint">
        With it an AI model writes the replies to your next answers. It does not use what you wrote
        before. You do not need an account.
      </p>
      <label htmlFor={id}>Invite code</label>
      <input id={id} name="code" autoComplete="off" spellCheck={false} maxLength={200} required />
      <button type="submit" disabled={busy}>
        Use the code
      </button>
      {message && <p role="alert">{message}</p>}
    </form>
  );
}

type DialogProps = {
  isNew: boolean;
  sharing: boolean;
  me: Me | null | undefined;
  name?: string;
  onSwap: () => void;
  onDone: () => void;
  onClose: () => void;
};

export function AccountDialog({ isNew, sharing, me, name, onSwap, onDone, onClose }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  const written = me && !me.username ? me.answers : 0;

  useEffect(() => dialog.current!.showModal(), []);

  return (
    <dialog ref={dialog} aria-labelledby={id} onClose={onClose}>
      <h2 id={id}>{isNew ? "Make an account" : "Sign in"}</h2>
      {isNew ? (
        <p>
          With an account you can open your Map in another browser too.
          {written > 0 && ` What you have written here moves into it: ${answers(written)}.`}
        </p>
      ) : (
        written > 0 && (
          <p>
            What you have written here does not move into that account ({answers(written)}). After
            you sign in nobody can get back to it, so delete it first if you do not want it to stay
            stored.
          </p>
        )
      )}
      <AccountForm key={String(isNew)} isNew={isNew} sharing={sharing} name={name} onDone={onDone} />
      <div className="choices">
        <button type="button" className="text" onClick={onSwap}>
          {isNew ? "I have an account" : "Make an account"}
        </button>
        {/* last, so that the focus starts in the first field */}
        <button type="button" className="text" onClick={() => dialog.current!.close()}>
          Close
        </button>
      </div>
    </dialog>
  );
}

// offline: the keyword program answers this person, so an invite code would change something
type InviteProps = { me: Me | null; offline: boolean; onTried: () => void };

export function InviteCode({ me, offline, onTried }: InviteProps) {
  const [joined, setJoined] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const onModel = joined && me !== null && me.provider !== "fake";
  if (!offline && !onModel) return null;

  function tried(worked: boolean) {
    setJoined(worked);
    onTried();
    // the form is gone after a code that worked
    if (worked) heading.current?.focus();
  }

  return (
    <section aria-label="Replies from an AI model">
      <h2 ref={heading} tabIndex={-1}>
        Replies from an AI model
      </h2>
      {/* always on the page, or a screen reader would not read out what appears in it */}
      <p role="status">{onModel && "An AI model writes the replies to your answers."}</p>
      {offline && (
        <details>
          <summary>I have an invite code</summary>
          <InviteForm onTried={tried} />
        </details>
      )}
    </section>
  );
}
