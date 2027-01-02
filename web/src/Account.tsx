import { type FormEvent, useId, useState } from "react";
import { type Credentials, type Me, newAccount, signIn } from "./api";
import { GoogleButton } from "./google";
import { answers } from "./kinds";
import { Dialog } from "./shell/Dialog";
import { Waiting } from "./Waiting";

export const HAS_GOOGLE = Boolean(import.meta.env.VITE_GOOGLE_CLIENT_ID);

// forTherapist: the new account is for a therapist
type FormProps = { isNew?: boolean; forTherapist?: boolean; name?: string; onDone: () => void };

export function AccountForm({ isNew = false, forTherapist = false, name, onDone }: FormProps) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [visible, setVisible] = useState(false);
  const id = useId();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    // read from the form itself, because a password manager can fill it in without a key press
    const typed = Object.fromEntries(new FormData(form)) as Credentials;
    setBusy(true);
    setError("");
    try {
      await (isNew ? newAccount(forTherapist ? { ...typed, therapist: true } : typed) : signIn(typed));
      onDone();
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
      form.querySelector<HTMLElement>("[name=password]")!.focus({ preventScroll: true });
    }
  }

  return (
    <form className="account-form" onSubmit={submit}>
      {/* Google opens an account that is there, or a client's. A therapist connects it afterwards */}
      {!forTherapist && <GoogleButton disabled={busy} />}
      {HAS_GOOGLE && !forTherapist && <p className="note">or with a name and password</p>}
      {forTherapist && (
        <div className="field">
          <label htmlFor={`${id}-shown`}>Name your clients see</label>
          <input
            id={`${id}-shown`}
            name="name"
            autoComplete="name"
            aria-describedby={`${id}-shown-hint`}
            maxLength={60}
            required
          />
          <p className="hint" id={`${id}-shown-hint`}>
            For example "Dr. Ana Ortiz".
          </p>
        </div>
      )}
      <div className="field">
        <label htmlFor={`${id}-name`}>Sign-in name</label>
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
          aria-describedby={isNew ? `${id}-name-hint` : undefined}
          maxLength={30}
          required
        />
        {isNew && (
          <p className="hint" id={`${id}-name-hint`}>
            3 to 30 letters, digits, - or _. Only you use it{forTherapist ? "" : ", and it can be made up"}.
          </p>
        )}
      </div>
      <div className="field">
        <label htmlFor={`${id}-password`}>Password</label>
        {isNew && (
          <p className="hint" id={`${id}-hint`}>
            At least 15 characters, for example a few words in a row. Keep it somewhere safe: this
            page never asks for your email, so there is no password reset.
          </p>
        )}
        <input
          id={`${id}-password`}
          name="password"
          type={visible ? "text" : "password"}
          autoComplete={isNew ? "new-password" : "current-password"}
          aria-describedby={isNew ? `${id}-hint` : undefined}
          minLength={isNew ? 15 : undefined}
          maxLength={200}
          required
        />
        <button type="button" className="text show" onClick={() => setVisible(!visible)}>
          {visible ? "Hide password" : "Show password"}
        </button>
      </div>
      <button type="submit" className="main" disabled={busy}>
        {isNew ? "Make the account" : "Sign in"}
      </button>
      {/* always there, or a screen reader would not read out what appears in it */}
      <div role="status" className="note">
        {busy && <Waiting what="account" />}
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </form>
  );
}

type DialogProps = {
  isNew: boolean;
  me: Me | null | undefined;
  name?: string;
  onSwap: () => void;
  onDone: () => void;
  onClose: () => void;
};

// for a guest who is in the app already. The sign-in screen has the same form
export function AccountDialog({ isNew, me, name, onSwap, onDone, onClose }: DialogProps) {
  const written = me && !me.username ? me.answers : 0;

  return (
    <Dialog title={isNew ? "Make an account" : "Sign in"} onClose={onClose}>
      {isNew ? (
        <p>
          With an account you can open your Map in another browser too.
          {written > 0 && ` What you have written here moves into it: ${answers(written)}.`}
        </p>
      ) : (
        written > 0 && (
          <p>
            What you have written here is not in that account ({answers(written)}). After you sign
            in you can move it there or delete it.
          </p>
        )
      )}
      <AccountForm key={String(isNew)} isNew={isNew} name={name} onDone={onDone} />
      <button type="button" className="text" onClick={onSwap}>
        {isNew ? "I have an account" : "Make an account"}
      </button>
    </Dialog>
  );
}

type AgainProps = { name: string; onDone: () => void; onGuest: () => void };

// the server took the token back while the page was open. What is in the box stays there
export function SignInAgain({ name, onDone, onGuest }: AgainProps) {
  return (
    <section aria-label="Sign in again" className="sign-in-again">
      <h2>Your sign-in has ended</h2>
      <p>It lasts 30 days. Sign in again to go on.</p>
      <AccountForm name={name} onDone={onDone} />
      <button type="button" className="text" onClick={onGuest}>
        Go on without the account
      </button>
    </section>
  );
}
