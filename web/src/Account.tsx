import { type FormEvent, useId, useRef, useState } from "react";
import { type Credentials, type Me, newAccount, signIn, signOut } from "./api";
import { answers } from "./kinds";
import { saveSession } from "./session";

type FormProps = { isNew?: boolean; name?: string; onDone: () => void };

export function AccountForm({ isNew = false, name, onDone }: FormProps) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const id = useId();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // read from the form itself, because a password manager can fill it in without a key press
    const typed = Object.fromEntries(new FormData(event.currentTarget)) as Credentials;
    setBusy(true);
    setError("");
    try {
      await (isNew ? newAccount(typed) : signIn(typed));
      onDone();
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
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
        <>
          <p className="hint">
            At least 15 characters, for example a few words in a row. Keep it somewhere safe: this
            page never asks for your email, so there is no password reset.
          </p>
          <details>
            <summary>I have an invite code</summary>
            <label htmlFor={`${id}-code`}>Invite code</label>
            <input id={`${id}-code`} name="invite_code" autoComplete="off" maxLength={200} />
          </details>
        </>
      )}
      <button type="submit" disabled={busy}>
        {isNew ? "Make the account" : "Sign in"}
      </button>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

type Props = { me: Me | null; onMade: () => void; onSignedIn: () => void; onSignedOut: () => void };

export function Account({ me, onMade, onSignedIn, onSignedOut }: Props) {
  const heading = useRef<HTMLHeadingElement>(null);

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
    </section>
  );
}
