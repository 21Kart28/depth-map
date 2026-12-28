import { type FormEvent, useId, useRef, useState } from "react";
import { type Credentials, type Me, newAccount, sendInviteCode, signIn, signOut } from "./api";
import { answers } from "./kinds";
import { saveSession } from "./session";

type FormProps = { isNew?: boolean; name?: string; onDone: () => void };

export function AccountForm({ isNew = false, name, onDone }: FormProps) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const id = useId();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    // read from the form itself, because a password manager can fill it in without a key press
    const typed = Object.fromEntries(new FormData(form)) as Credentials;
    setBusy(true);
    setError("");
    try {
      await (isNew ? newAccount(typed) : signIn(typed));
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
        type="password"
        autoComplete={isNew ? "new-password" : "current-password"}
        minLength={isNew ? 15 : undefined}
        maxLength={200}
        required
      />
      {isNew && (
        <p className="hint">
          At least 15 characters, for example a few words in a row. Keep it somewhere safe: this
          page never asks for your email, so there is no password reset.
        </p>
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

// offline: the keyword program answers this person, so an invite code would change something
type Props = { me: Me | null; offline: boolean; onCodeTried: () => void; onMade: () => void; onSignedIn: () => void; onSignedOut: () => void };

export function Account({ me, offline, onCodeTried, onMade, onSignedIn, onSignedOut }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);
  const onModel = me !== null && me.provider !== "fake";

  // the form or button that was used is gone afterwards, so the focus moves to the heading
  function done(tell: () => void) {
    tell();
    heading.current?.focus();
  }

  async function leave() {
    // signed out here even when the server cannot be told
    await signOut().catch(() => {});
    saveSession(null);
    done(onSignedOut);
  }

  return (
    <section aria-label="Account">
      <h2 ref={heading} tabIndex={-1}>
        Account
      </h2>
      {me?.username ? (
        <>
          <p>
            Signed in as <strong>{me.username}</strong>.
          </p>
          <div className="choices">
            <button type="button" className="outlined" onClick={leave}>
              Sign out
            </button>
          </div>
        </>
      ) : (
        <>
          <p>You do not need one. With an account you can open your Map in another browser too.</p>
          <details>
            <summary>Make an account</summary>
            {me && me.answers > 0 && <p>What you have written here moves into it: {answers(me.answers)}.</p>}
            <AccountForm isNew onDone={() => done(onMade)} />
          </details>
          <details>
            <summary>Sign in</summary>
            {me && me.answers > 0 && (
              <p>
                What you have written here does not move into that account ({answers(me.answers)}).
                After you sign in nobody can get back to it, so delete it first if you do not want
                it to stay stored.
              </p>
            )}
            <AccountForm onDone={() => done(onSignedIn)} />
          </details>
        </>
      )}
      {/* always on the page, or a screen reader would not read out what appears in it */}
      <p role="status">{onModel && "An AI model writes the replies to your answers."}</p>
      {offline && (
        <details>
          <summary>I have an invite code</summary>
          <InviteForm onTried={(joined) => (joined ? done(onCodeTried) : onCodeTried())} />
        </details>
      )}
    </section>
  );
}
