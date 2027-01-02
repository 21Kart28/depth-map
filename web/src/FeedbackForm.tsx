import { type FormEvent, useState } from "react";
import { postFeedback } from "./api";
import { CrisisLine } from "./Notice";

export function FeedbackForm() {
  const [text, setText] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setSaved(false);
    setError("");
    try {
      await postFeedback(text);
      setText("");
      setSaved(true);
    } catch (failure) {
      setError((failure as Error).message);
    }
    setBusy(false);
  }

  return (
    <form className="feedback" onSubmit={submit}>
      <label htmlFor="feedback">What confused you, or what would you change?</label>
      <textarea
        id="feedback"
        rows={3}
        maxLength={2000}
        value={text}
        readOnly={busy}
        onChange={(event) => setText(event.target.value)}
      />
      <button type="submit" className="outlined" disabled={busy || !text.trim()}>
        {busy ? "Sending..." : "Send feedback"}
      </button>
      <div role="status">
        {error}
        {saved && (
          <>
            <p>Thanks, it was saved.</p>
            <p>Nobody reads these as they come in.</p>
            <CrisisLine />
          </>
        )}
      </div>
    </form>
  );
}
