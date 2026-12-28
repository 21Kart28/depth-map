import { useRef, useState } from "react";
import { type Me, deleteAnswers, deleteMe, getExport, isUnknownToken } from "./api";
import { answers } from "./kinds";
import { saveSession } from "./session";

type Choice = "answers" | "everything";

type Props = { me: Me | null; onDeleted: () => void; onLost: () => void };

export function YourData({ me, onDeleted, onLost }: Props) {
  const [asking, setAsking] = useState<Choice | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);

  async function run(step: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await step();
    } catch (failure) {
      setMessage((failure as Error).message);
      if (isUnknownToken(failure)) onLost();
    } finally {
      setBusy(false);
    }
  }

  function download() {
    return run(async () => {
      const text = JSON.stringify(await getExport(), null, 2);
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
      link.download = "depth-map-answers.json";
      link.click();
    });
  }

  function remove(choice: Choice) {
    return run(async () => {
      if (choice === "answers") {
        await deleteAnswers();
      } else {
        await deleteMe();
        saveSession(null);
      }
      setMessage(choice === "answers" ? "Your answers are deleted." : "Everything is deleted.");
      close();
      onDeleted();
    });
  }

  function close() {
    setAsking(null);
    heading.current?.focus();
  }

  return (
    <section aria-label="Your data">
      <h2 id="your-data" ref={heading} tabIndex={-1}>
        Your data
      </h2>
      {me ? (
        <p>
          {answers(me.answers)} stored, with the replies, your changes to the Map and any feedback
          you sent.
        </p>
      ) : (
        <p>Nothing is stored about you. That starts with the first answer you send.</p>
      )}
      {me && !asking && (
        <div className="choices">
          <button type="button" className="outlined" onClick={download} disabled={busy}>
            Download my data
          </button>
          {me.username && (
            <button type="button" className="outlined" onClick={() => setAsking("answers")}>
              Delete my answers
            </button>
          )}
          <button type="button" className="outlined" onClick={() => setAsking("everything")}>
            {me.username ? "Delete my account" : "Delete everything"}
          </button>
        </div>
      )}
      {me && asking && (
        <div role="group" aria-label="Are you sure?" className="sure">
          <p id="sure">
            {asking === "answers"
              ? `This deletes ${answers(me.answers)}, your Map and your feedback. Your account stays.`
              : `This deletes ${answers(me.answers)}, your Map, your feedback${me.username ? " and your account" : ""}.`}{" "}
            It cannot be undone.
          </p>
          <div className="choices">
            {/* the focus starts on the answer that does no harm */}
            <button type="button" className="outlined" aria-describedby="sure" autoFocus onClick={close}>
              Keep it
            </button>
            <button type="button" className="danger" disabled={busy} onClick={() => remove(asking)}>
              Delete for good
            </button>
          </div>
        </div>
      )}
      {message && <p role="status">{message}</p>}
    </section>
  );
}
