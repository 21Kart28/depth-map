import { type FormEvent, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { putName } from "./api";

// whom: who sees the name
type Props = { name: string; whom: "Your clients" | "Your therapist"; onSaved: () => Promise<void> };

// the name other people see, which is not the one for signing in
export function NameSetting({ name, whom, onSaved }: Props) {
  const [isOpen, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const button = useRef<HTMLButtonElement>(null);
  const verb = whom === "Your clients" ? "see" : "sees";

  function close() {
    flushSync(() => setOpen(false));
    button.current?.focus();
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = (new FormData(event.currentTarget).get("name") as string).trim();
    setBusy(true);
    setError("");
    try {
      if (typed !== name) {
        await putName(typed);
        await onSaved();
      }
      close();
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!isOpen) {
    return (
      <p>
        The name {whom.toLowerCase()} {verb}: {name}{" "}
        <button ref={button} type="button" className="text" onClick={() => setOpen(true)}>
          Change it
        </button>
      </p>
    );
  }
  return (
    <form className="account-form" onSubmit={save}>
      <div className="field">
        <label htmlFor="shown-name">
          Name {whom.toLowerCase()} {verb}
        </label>
        <input id="shown-name" name="name" defaultValue={name} autoFocus autoComplete="name" maxLength={60} required />
      </div>
      <div className="actions">
        <button type="submit" className="outlined" disabled={busy}>
          Save the name
        </button>
        <button type="button" className="quiet" disabled={busy} onClick={close}>
          Cancel
        </button>
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
    </form>
  );
}
