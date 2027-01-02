import { useRef, useState } from "react";
import { call, isUnknownToken } from "../api";
import { answers } from "../kinds";
import "./google.css";
import { dropGuest, myGuests, putOff } from "./guests";

const move = (token: string) => call<void>("/me/guest", "POST", { guest_token: token });
const remove = (token: string) => call<void>("/me", "DELETE", undefined, token);

// another tab can have moved or deleted them first
const isGone = (token: string) =>
  call("/me", "GET", undefined, token).then(
    () => false,
    (failure) => isUnknownToken(failure),
  );

// canMove: false for a therapist's account, which has no Map to move them to
type Props = { count: number; canMove?: boolean; onDone: () => void };

// For someone who wrote as a guest and then signed in to an account that was there before. The
// guest's key is thrown away only after the server has moved or deleted the answers
export function MoveAnswers({ count, canMove = true, onDone }: Props) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const it = count === 1 ? "it" : "them";

  async function finish(step: (token: string) => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      for (const { token } of myGuests()) {
        try {
          await step(token);
        } catch (failure) {
          if (!(await isGone(token))) throw failure;
        }
        dropGuest(token);
      }
      onDone();
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  function keep() {
    setAsking(false);
    heading.current?.focus();
  }

  return (
    <section aria-label="Answers from before you signed in" className="google-box google-move">
      <h2 ref={heading} tabIndex={-1}>
        You wrote {answers(count)} here before you signed in
      </h2>
      <p>
        {canMove
          ? `${count === 1 ? "It is" : "They are"} not in your account yet.`
          : `A therapist's account holds no answers, so ${count === 1 ? "it" : "they"} cannot move there.`}
        {!asking && ` What should happen to ${it}?`}
      </p>
      {asking ? (
        <div role="group" aria-label="Are you sure?" className="google-sure">
          <p id="google-sure">
            This deletes {answers(count)}, with the replies and what was changed on that Map. It
            cannot be undone. Your account stays as it is.
          </p>
          <div className="google-row">
            {/* the focus starts on the answer that does no harm */}
            <button type="button" aria-describedby="google-sure" autoFocus disabled={busy} onClick={keep}>
              Keep {it}
            </button>
            <button type="button" className="is-danger" disabled={busy} onClick={() => finish(remove)}>
              Delete for good
            </button>
          </div>
        </div>
      ) : (
        <dl>
          {canMove && (
            <div>
              <dt>
                <button type="button" disabled={busy} onClick={() => finish(move)}>
                  Move my {count === 1 ? "answer" : "answers"}
                </button>
              </dt>
              <dd>
                Into your account, with the replies and what you changed on the Map. You can then
                open {it} wherever you sign in. A therapist sees none of it until you share an
                answer.
              </dd>
            </div>
          )}
          <div>
            <dt>
              <button type="button" disabled={busy} onClick={() => setAsking(true)}>
                Delete {it}
              </button>
            </dt>
            <dd>For good. What is in your account stays.</dd>
          </div>
          <div>
            <dt>
              <button type="button" className="is-quiet" disabled={busy} onClick={putOff}>
                Decide later
              </button>
            </dt>
            <dd>If someone else wrote {it}, or you are not sure. You are asked again next time.</dd>
          </div>
        </dl>
      )}
      <p role="status">{busy && "One moment..."}</p>
      {error && (
        <p role="alert" className="google-error">
          {error}
        </p>
      )}
    </section>
  );
}
