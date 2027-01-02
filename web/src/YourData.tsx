import { useRef, useState } from "react";
import { type Me, deleteAnswers, deleteMe, getExport, isUnknownToken } from "./api";
import { answers } from "./kinds";
import type { Side } from "./session";
import { Section } from "./shell/Section";

type Choice = "answers" | "everything";

type Props = {
  me: Me | null;
  side: Side;
  onAnswersDeleted: () => void;
  onEverythingDeleted: () => void;
  onLost: () => void;
};

// what there is of this person, and what goes with it
const STORED: Record<Side, (count: string) => string> = {
  therapist: () =>
    "Your account, your open invitations, and for each client the dates and the agreement you entered.",
  client: (count) =>
    `${count} stored, with their themes, your line for the next session, what you share, who looked and any feedback you sent.`,
  journal: (count) => `${count} stored, with the replies, your changes to the map and any feedback you sent.`,
  none: (count) => `${count} stored.`,
};
const GONE: Record<Side, (count: string) => string> = {
  therapist: () =>
    "your invitations, and the dates and agreements you entered. Your clients keep their answers, and you can no longer open them. Their list of who looked keeps your name",
  client: (count) =>
    `${count} and the map made from them, your line for the next session, your feedback, and the connection to your therapist with the list of who looked. What your therapist has read or copied stays with them`,
  journal: (count) => `${count}, your map and your feedback`,
  none: (count) => `${count}, your map and your feedback`,
};

export function YourData({ me, side, onAnswersDeleted, onEverythingDeleted, onLost }: Props) {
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
      if (choice === "everything") {
        await deleteMe();
        return onEverythingDeleted();
      }
      await deleteAnswers();
      setMessage("Your answers are deleted.");
      close();
      onAnswersDeleted();
    });
  }

  function close() {
    setAsking(null);
    heading.current?.focus();
  }

  return (
    <Section title="Your data" heading={heading}>
      {me ? (
        <p>{STORED[side](answers(me.answers))}</p>
      ) : (
        <p>Nothing is stored about you. That starts with the first answer you send.</p>
      )}
      {me && !asking && (
        <div className="actions">
          <button type="button" className="outlined" onClick={download} disabled={busy}>
            Download my data
          </button>
          {me.username && side !== "therapist" && (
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
            This deletes {asking === "everything" && me.username && "your account, "}
            {GONE[side](answers(me.answers))}. {asking === "answers" && "Your account stays. "}
            {asking === "answers" &&
              me.has_therapist &&
              "For 30 days your therapist's list says that you no longer share. "}
            It cannot be undone.
          </p>
          <div className="actions">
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
    </Section>
  );
}
