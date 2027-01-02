import { type FormEvent, useEffect, useId, useState } from "react";
import { ApiError, call, isUnknownToken } from "../api";
import { savedSession } from "../session";
import { setAdding, useAdding } from "./adding";
import { GoButton } from "./GoogleButton";
import "./google.css";
import { type Code, hasGoogle } from "./trip";

// what opens this account
type WaysIn = { google: boolean; password: boolean };

type Props = { onLost: () => void };

export function GoogleSettings({ onLost }: Props) {
  // a guest signs in with the button on the sign-in form and has nothing to set here
  if (!hasGoogle || !savedSession()?.username) return null;
  return <Settings onLost={onLost} />;
}

function Settings({ onLost }: Props) {
  // null when the server has no Google sign-in
  const [ways, setWays] = useState<WaysIn | null>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // what came back from Google, for an account that is adding it
  const back = useAdding();
  const id = useId();

  async function run(step: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    setError("");
    try {
      await step();
    } catch (failure) {
      setError((failure as Error).message);
      if (isUnknownToken(failure)) onLost();
    } finally {
      setBusy(false);
    }
  }

  const read = () =>
    run(async () => {
      try {
        setWays(await call<WaysIn>("/me/google"));
      } catch (failure) {
        if (!(failure instanceof ApiError && failure.status === 404)) throw failure;
        setWays(null);
      }
    });

  useEffect(() => {
    read();
  }, []);

  function connect(code: Code, password: string) {
    return run(async () => {
      try {
        await call<void>("/me/google", "POST", { ...code, password });
      } catch (failure) {
        // after a wrong password the code still works. After anything else a new one is needed
        if (!(failure instanceof ApiError && failure.status === 403)) setAdding(null);
        throw failure;
      }
      setAdding(null);
      setWays({ google: true, password: true });
      setMessage("Connected. From now on Google opens this account too.");
    });
  }

  const disconnect = () =>
    run(async () => {
      await call<void>("/me/google", "DELETE");
      setWays({ google: false, password: true });
      setMessage("Disconnected. Sign in with your name and password from now on.");
    });

  if (ways === null) return null;
  return (
    <div role="group" aria-labelledby={id} className="google-box">
      <h3 id={id}>Sign in with Google</h3>
      {ways && !ways.google && back && "code" in back && (
        <PasswordForm
          busy={busy}
          onSend={(password) => connect({ code: back.code, verifier: back.verifier }, password)}
          onCancel={() => setAdding(null)}
        />
      )}
      {ways && !ways.google && !(back && "code" in back) && (
        <>
          <p>
            Not connected. If you connect it, Google opens this account too. Google will then know
            that you use this site. It gives us a number for you, and no name or email.
          </p>
          <div className="google-row">
            <GoButton purpose="add" disabled={busy} />
          </div>
        </>
      )}
      {ways?.google && ways.password && (
        <>
          <p>
            Connected. Google opens this account, and so do your name and password. Disconnecting
            also signs you out on your other devices.
          </p>
          <div className="google-row">
            <button type="button" disabled={busy} onClick={disconnect}>
              Disconnect Google
            </button>
          </div>
        </>
      )}
      {ways?.google && !ways.password && (
        <p>
          Connected. This account has no password, so Google is the only way in and cannot be
          disconnected. A password cannot be added to it yet. To stop using Google here, download
          your data and delete the account.
        </p>
      )}
      {ways?.google && (
        <p className="google-small">
          Signing out here does not sign you out of Google. On a shared computer, do that too.
        </p>
      )}
      <p role="status">{message || (busy && "One moment...")}</p>
      {(error || (back && "error" in back)) && (
        <p role="alert" className="google-error">
          {error || (back && "error" in back && back.error)}
        </p>
      )}
      {!ways && error && (
        <div className="google-row">
          <button type="button" disabled={busy} onClick={read}>
            Try again
          </button>
        </div>
      )}
    </div>
  );
}

type FormProps = { busy: boolean; onSend: (password: string) => void; onCancel: () => void };

function PasswordForm({ busy, onSend, onCancel }: FormProps) {
  const id = useId();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onSend(new FormData(event.currentTarget).get("password") as string);
  }

  return (
    <form onSubmit={submit}>
      <p>
        One more step. Type the password of this account, so that nobody else at this screen can
        add a Google account of their own.
      </p>
      <label htmlFor={id}>Password</label>
      <input
        id={id}
        name="password"
        type="password"
        autoComplete="current-password"
        maxLength={200}
        required
        autoFocus
      />
      <div className="google-row">
        <button type="submit" disabled={busy}>
          Connect Google
        </button>
        <button type="button" className="is-quiet" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
