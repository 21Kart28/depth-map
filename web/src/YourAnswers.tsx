import { type ReactNode, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { AnalysisView, nameOf } from "./AnalysisView";
import { LISTED, type StoredEntry, deleteEntry, isUnknownToken } from "./api";
import { IN_DANGER } from "./crisis";
import { answers, day } from "./kinds";
import { Linked } from "./Linked";
import { short } from "./short";
import { focusTitle, goInstead } from "./shell/address";

// more than the two lines the list shows, and not all of it, for a screen reader
const START = 140;

type Props = {
  entries: StoredEntry[] | null;
  // how many answers the server has, once it has said so; the list is read again when it changes
  count?: number;
  // the id of the answer in the address
  picked: string | null;
  disabled: boolean;
  onRead: () => Promise<void>;
  onDeleted: (ids: string[]) => void;
  onLost: () => void;
};

const linkTo = (id: string) => `answer-${id}`;

export function YourAnswers({ entries, count, picked, disabled, onRead, onDeleted, onLost }: Props) {
  const [message, setMessage] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const before = useRef(picked);
  const chosen = entries?.find((entry) => entry.id === picked);
  // a wide screen has room for one beside the list. It does not start with one that got no reply,
  // because that may be about danger
  const open = chosen ?? entries?.find((entry) => entry.analysis);

  useEffect(() => {
    if (count) onRead().catch((failure: Error) => setMessage(failure.message));
  }, [count]);

  // to the answer that was picked, and back to its place in the list
  useEffect(() => {
    const last = before.current;
    before.current = picked;
    if (picked === last) return;
    if (picked) {
      setMessage("");
      heading.current?.focus({ preventScroll: true });
      heading.current?.scrollIntoView({ block: "nearest" });
    } else if (last) {
      document.getElementById(linkTo(last))?.focus();
    }
  }, [picked]);

  async function remove(ids: string[]) {
    setMessage("");
    try {
      await deleteEntry(ids[0]);
    } catch (failure) {
      setMessage((failure as Error).message);
      if (isUnknownToken(failure)) onLost();
      return;
    }
    onDeleted(ids);
    // the person can be on another screen by now, and writing
    if (!["#answers", ...ids.map((id) => `#answers/${id}`)].includes(location.hash)) return;
    goInstead("answers");
    setMessage(ids.length > 1 ? `${ids.length} answers are deleted.` : "The answer is deleted.");
    focusTitle();
  }

  if (!count || !entries?.length) {
    return (
      <div className="empty">
        <p role="status">{message}</p>
        {count === 0 ? (
          <>
            <p>What you write is kept here, newest first.</p>
            <p>
              <a href="#today">Answer a question</a>
            </p>
          </>
        ) : (
          !message && <p>One moment...</p>
        )}
      </div>
    );
  }

  return (
    <div className={chosen ? "answers has-picked" : "answers"}>
      <div className="list">
        <p role="status" className="note">
          {message || soFar(count, entries)}
        </p>
        <ul>
          {entries.map((entry) => (
            <li key={entry.id}>
              <a
                href={`#answers/${entry.id}`}
                id={linkTo(entry.id)}
                aria-current={entry === open ? "true" : undefined}
                className={entry === chosen ? "chosen" : undefined}
              >
                <span className="start">{short(entry.response, START)}</span>
                <span className="note">
                  {[
                    day(entry.created_at),
                    entry.follow_up_to && "follow-up",
                    ...(entry.analysis?.themes.map(nameOf) ?? []),
                  ]
                    .filter(Boolean)
                    .join(", ")}
                </span>
              </a>
            </li>
          ))}
        </ul>
        {count > LISTED && (
          <p className="hint">
            These are the newest {LISTED}. "Download my data" in the settings has all {count}.
          </p>
        )}
      </div>
      {open && (
        <article aria-label="Open answer">
          <a href="#answers" className="all">
            All answers
          </a>
          <Answer
            key={open.id}
            entry={open}
            heading={
              <h2 ref={heading} tabIndex={-1}>
                {new Date(open.created_at).toLocaleDateString("en-US", {
                  weekday: "long",
                  month: "long",
                  day: "numeric",
                  year: "numeric",
                })}
              </h2>
            }
            ids={[open.id, ...followUps(open.id, entries)]}
            disabled={disabled}
            onDelete={remove}
          />
        </article>
      )}
    </div>
  );
}

// "24 answers since Oct 11, 2026"
function soFar(count: number, entries: StoredEntry[]): string {
  // the oldest one is not in a list that was cut off
  if (count !== entries.length) return answers(count);
  const first = entries[entries.length - 1].created_at;
  return `${answers(count)} since ${day(first)}, ${new Date(first).getFullYear()}`;
}

// the answers to the question a reply asked back, and to the reply after that
function followUps(id: string, entries: StoredEntry[]): string[] {
  return entries
    .filter((entry) => entry.follow_up_to === id)
    .flatMap((entry) => [entry.id, ...followUps(entry.id, entries)]);
}

type AnswerProps = {
  entry: StoredEntry;
  heading: ReactNode;
  // this answer and the follow-ups that go with it
  ids: string[];
  disabled: boolean;
  onDelete: (ids: string[]) => Promise<void>;
};

function Answer({ entry, heading, ids, disabled, onDelete }: AnswerProps) {
  const [asking, setAsking] = useState(false);
  const deleteButton = useRef<HTMLButtonElement>(null);
  const [busy, setBusy] = useState(false);
  const { analysis } = entry;

  function keep() {
    flushSync(() => setAsking(false));
    deleteButton.current?.focus();
  }

  return (
    <>
      {heading}
      <p className="note">{entry.question_text}</p>
      <blockquote>{entry.response}</blockquote>
      {analysis ? (
        <AnalysisView analysis={analysis} />
      ) : (
        <p>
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
          <div className="actions">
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
        <div className="actions">
          <button
            type="button"
            className="quiet"
            ref={deleteButton}
            disabled={disabled}
            onClick={() => setAsking(true)}
          >
            Delete this answer
          </button>
        </div>
      )}
    </>
  );
}
