import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { LISTED } from "../api";
import { answers, day } from "../kinds";
import { short } from "../short";
import { focusTitle, goInstead } from "../shell/address";
import type { Client } from "./useClient";
import { WhoReads } from "./WhoReads";

// more than the two lines the list shows, and not all of it, for a screen reader
const START = 140;
const linkTo = (id: string) => `answer-${id}`;

type Props = { client: Client; base: string; picked: string | null };

// all of the client's answers, each with who can read it
export function Answers({ client, base, picked }: Props) {
  const { mine, share, error } = client;
  const entries = mine!.entries;
  const heading = useRef<HTMLHeadingElement>(null);
  const before = useRef(picked);
  const [message, setMessage] = useState("");
  const chosen = entries.find((entry) => entry.id === picked);
  // a wide screen has room for one beside the list. Not one that was flagged
  const open = chosen ?? entries.find((entry) => entry.analysis);

  // to the answer that was picked, and back to its place in the list
  useEffect(() => {
    const last = before.current;
    before.current = picked;
    client.clear();
    if (picked === last) return;
    if (picked) {
      setMessage("");
      heading.current?.focus({ preventScroll: true });
      heading.current?.scrollIntoView({ block: "nearest" });
    } else if (last) {
      document.getElementById(linkTo(last))?.focus();
    }
  }, [picked]);

  async function remove(id: string) {
    if (!(await client.remove(id))) return;
    goInstead(`${base}answers`);
    setMessage("The answer is deleted.");
    focusTitle();
  }

  if (!entries.length) {
    return (
      <div className="empty">
        <p role="status">{message}</p>
        <p>You have no answers yet.</p>
        <p>
          <a href={`#${base}today`}>Answer a question</a>
        </p>
      </div>
    );
  }

  const shown = share ? entries.filter((entry) => share.shown.includes(entry.id)).length : 0;
  return (
    <div className={chosen ? "answers has-picked" : "answers"}>
      <div className="list">
        <p role="status" className="note">
          {message ||
            `${answers(entries.length)}. ${share ? `${share.therapist} can read ${shown}.` : "No therapist sees them."}`}
        </p>
        <ul aria-label="Your answers">
          {entries.map((entry) => (
            <li key={entry.id}>
              <a
                href={`#${base}answers/${entry.id}`}
                id={linkTo(entry.id)}
                aria-current={entry === open ? "true" : undefined}
                className={entry === chosen ? "chosen" : undefined}
              >
                <span className="start">{short(entry.response, START)}</span>
                <span className="note">
                  {day(entry.created_at)}
                  {/* the line above says how many are */}
                  {share && !share.shown.includes(entry.id) && ", not shared"}
                </span>
              </a>
            </li>
          ))}
        </ul>
        {entries.length === LISTED && <p className="hint">These are your newest {LISTED} answers.</p>}
      </div>
      {open && (
        <article aria-label="Open answer">
          <a href={`#${base}answers`} className="all">
            All answers
          </a>
          <h2 ref={heading} tabIndex={-1}>
            {new Date(open.created_at).toLocaleDateString("en-US", {
              weekday: "long",
              month: "long",
              day: "numeric",
              year: "numeric",
            })}
          </h2>
          <p className="note">{open.question_text}</p>
          <blockquote>{open.response}</blockquote>
          <WhoReads key={open.id} client={client} entry={open} />
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <Delete key={`delete ${open.id}`} disabled={client.busy !== null} onDelete={() => remove(open.id)} />
        </article>
      )}
    </div>
  );
}

function Delete({ disabled, onDelete }: { disabled: boolean; onDelete: () => void }) {
  const [asking, setAsking] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  function keep() {
    flushSync(() => setAsking(false));
    button.current?.focus();
  }

  if (!asking) {
    return (
      <div className="actions">
        <button ref={button} type="button" className="quiet" disabled={disabled} onClick={() => setAsking(true)}>
          Delete this answer
        </button>
      </div>
    );
  }
  return (
    <div role="group" aria-label="Are you sure?" className="sure">
      <p id="sure-delete">
        This deletes the answer here, and it leaves your therapist's page too. What was read or copied
        before stays with them. It cannot be undone.
      </p>
      <div className="actions">
        <button type="button" className="outlined" aria-describedby="sure-delete" autoFocus onClick={keep}>
          Keep it
        </button>
        <button type="button" className="danger" disabled={disabled} onClick={onDelete}>
          Delete for good
        </button>
      </div>
    </div>
  );
}
