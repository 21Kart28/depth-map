import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { AnalysisView, nameOf } from "./AnalysisView";
import { LISTED, type StoredEntry, deleteEntry, getEntries, isUnknownToken } from "./api";
import { answers, day } from "./kinds";
import { Linked } from "./Linked";
import { IN_DANGER } from "./Notice";

const AT_ONCE = 10;

type Props = {
  // how many answers the server has; the list is read again when it changes
  count: number;
  disabled: boolean;
  onDeleted: (ids: string[]) => void;
  onLost: () => void;
};

export function YourAnswers({ count, disabled, onDeleted, onLost }: Props) {
  const [entries, setEntries] = useState<StoredEntry[]>([]);
  const [shown, setShown] = useState(AT_ONCE);
  const [message, setMessage] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    // a list that was asked for before the last change is out of date
    let late = false;
    getEntries().then(
      (list) => late || setEntries(list),
      (failure: Error) => late || setMessage(failure.message),
    );
    return () => {
      late = true;
    };
  }, [count]);

  async function remove(ids: string[]) {
    setMessage("");
    try {
      await deleteEntry(ids[0]);
    } catch (failure) {
      setMessage((failure as Error).message);
      if (isUnknownToken(failure)) onLost();
      return;
    }
    setEntries((now) => now.filter((entry) => !ids.includes(entry.id)));
    setMessage(ids.length > 1 ? `${ids.length} answers are deleted.` : "The answer is deleted.");
    heading.current?.focus();
    onDeleted(ids);
  }

  return (
    <section aria-label="Your answers" className="your-answers">
      <h2 id="your-answers" ref={heading} tabIndex={-1}>
        Your answers
      </h2>
      <p role="status">{message}</p>
      {entries.slice(0, shown).map((entry) => (
        <Answer
          key={entry.id}
          entry={entry}
          ids={[entry.id, ...followUps(entry.id, entries)]}
          disabled={disabled}
          onDelete={remove}
        />
      ))}
      {shown < entries.length && (
        <button type="button" className="outlined" onClick={() => setShown(shown + AT_ONCE)}>
          Show more
        </button>
      )}
      {shown >= LISTED && count > LISTED && (
        <p className="hint">
          These are the newest {LISTED}. "Download my data" below has all {count}.
        </p>
      )}
    </section>
  );
}

// the answers to the question a reply asked back, and to the reply after that
function followUps(id: string, entries: StoredEntry[]): string[] {
  return entries
    .filter((entry) => entry.follow_up_to === id)
    .flatMap((entry) => [entry.id, ...followUps(entry.id, entries)]);
}

type AnswerProps = {
  entry: StoredEntry;
  // this answer and the follow-ups that go with it
  ids: string[];
  disabled: boolean;
  onDelete: (ids: string[]) => Promise<void>;
};

function Answer({ entry, ids, disabled, onDelete }: AnswerProps) {
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState(false);
  const deleteButton = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const { analysis } = entry;

  function keep() {
    flushSync(() => setAsking(false));
    deleteButton.current?.focus();
  }

  return (
    <details open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <span className="note">
          {day(entry.created_at)}
          {entry.follow_up_to && ", follow-up"}
        </span>
        <span>
          {entry.question_text}
          {analysis && analysis.themes.length > 0 && (
            <span className="note">{analysis.themes.map(nameOf).join(", ")}</span>
          )}
        </span>
      </summary>
      {open && (
        <div>
          <blockquote>{entry.response}</blockquote>
          {analysis ? (
            <AnalysisView analysis={analysis} />
          ) : (
            <p className="hint">
              This answer got no reflection. <Linked text={IN_DANGER} />
            </p>
          )}
          {asking ? (
            <div role="group" aria-label="Are you sure?" className="sure">
              <p>
                {ids.length > 1
                  ? `This deletes the answer and what you wrote after it to the same question: ${answers(ids.length)}, with the replies.`
                  : "This deletes the answer and its reply."}{" "}
                It cannot be undone.
              </p>
              <div className="choices">
                <button type="button" className="outlined" autoFocus onClick={keep}>
                  Keep it
                </button>
                <button
                  type="button"
                  className="danger"
                  disabled={disabled || busy}
                  onClick={async () => {
                    setBusy(true);
                    await onDelete(ids);
                    setBusy(false);
                  }}
                >
                  Delete for good
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              className="text"
              ref={deleteButton}
              disabled={disabled}
              onClick={() => setAsking(true)}
            >
              Delete this answer
            </button>
          )}
        </div>
      )}
    </details>
  );
}
