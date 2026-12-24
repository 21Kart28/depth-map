import { type FormEvent, useState } from "react";
import { postFeedback } from "./api";

export function FeedbackForm({ clientId }: { clientId: string }) {
  const [text, setText] = useState("");
  const [message, setMessage] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await postFeedback(clientId, text);
      setText("");
      setMessage("Thanks, it was saved.");
    } catch (failure) {
      setMessage((failure as Error).message);
    }
  }

  return (
    <form onSubmit={submit}>
      <label htmlFor="feedback">What confused you, or what would you change?</label>
      <textarea
        id="feedback"
        rows={3}
        maxLength={2000}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <button type="submit" disabled={!text.trim()}>
        Send feedback
      </button>
      {message && <p role="status">{message}</p>}
    </form>
  );
}
