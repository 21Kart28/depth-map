import { type FormEvent, useEffect, useRef, useState } from "react";
import { type Invitation, type NewInvitation, deleteInvitation, getInvitations, postInvitation } from "../api";
import { InvitationText, invites } from "../client/InvitationText";
import { day } from "../kinds";

const TOLD =
  "I have told my client that this is optional, that an AI company processes the answers, and that saying no or stopping does not change their care.";

// a code for one client. Before there is one, the therapist writes what to do in an emergency and
// says that the client knows it is optional
export function Invite() {
  const [open, setOpen] = useState<Invitation[]>([]);
  const [made, setMade] = useState<NewInvitation | null>(null);
  const [emergency, setEmergency] = useState("");
  const [isBusy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const result = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    getInvitations()
      .then(setOpen)
      .catch((failure: Error) => setError(failure.message));
  }, []);

  useEffect(() => {
    if (made) result.current?.focus();
  }, [made]);

  async function make(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const next = await postInvitation(emergency.trim());
      setMade(next);
      setOpen((now) => [next, ...now]);
    } catch (failure) {
      setError((failure as Error).message);
    }
    setBusy(false);
  }

  async function takeBack(id: string) {
    setError("");
    try {
      await deleteInvitation(id);
      setOpen((now) => now.filter((one) => one.id !== id));
      if (made?.id === id) setMade(null);
    } catch (failure) {
      setError((failure as Error).message);
    }
  }

  return (
    <div className="invite">
      <h1 id="title" tabIndex={-1}>
        Invite a client
      </h1>
      <div className="invite-parts">
        <div>
          {made ? (
            <Made made={made} heading={result} onAgain={() => setMade(null)} />
          ) : (
            <form onSubmit={make}>
              <label htmlFor="emergency">What should your client do in an emergency between sessions?</label>
              <p className="note" id="emergency-note">
                Your client reads this before they answer, and again if an answer shows signs of danger.
              </p>
              <textarea
                id="emergency"
                aria-describedby="emergency-note"
                rows={3}
                maxLength={500}
                required
                placeholder="For example: Call 911 or 988. I do not read answers between sessions."
                value={emergency}
                onChange={(event) => setEmergency(event.target.value)}
              />
              <label className="tick">
                <input type="checkbox" required />
                <span>{TOLD}</span>
              </label>
              <button type="submit" className="main" disabled={isBusy}>
                {isBusy ? "Making it" : "Make the invitation"}
              </button>
            </form>
          )}
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          {open.length > 0 && (
            <section className="invite-open">
              <h2>Waiting for an answer</h2>
              <p className="note">An invitation that was turned down looks the same as one that was not opened.</p>
              <ul>
                {open.map((one) => (
                  <li key={one.id}>
                    <span>
                      Made {day(one.created_at)}, works until {day(one.expires_at)}
                    </span>
                    <button
                      type="button"
                      className="text"
                      aria-label={`Take back the invitation of ${day(one.created_at)}`}
                      onClick={() => takeBack(one.id)}
                    >
                      Take back
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
        <Reads emergency={emergency.trim()} />
      </div>
    </div>
  );
}

type MadeProps = { made: NewInvitation; heading: React.Ref<HTMLHeadingElement>; onAgain: () => void };

function Made({ made, heading, onAgain }: MadeProps) {
  const [said, setSaid] = useState("");
  const link = `${location.origin}${location.pathname}#invite/${made.code}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setSaid("Copied.");
    } catch {
      setSaid("The browser did not allow copying. Select the link and copy it by hand.");
    }
  }

  return (
    <section className="invite-made">
      <h2 ref={heading} tabIndex={-1}>
        Give this link to your client
      </h2>
      <p className="code">{link}</p>
      <p>
        It works once, until {day(made.expires_at)}. This site sends nothing, so send it the way you
        usually reach your client. Nobody can show it to you again.
      </p>
      <p className="actions">
        <button type="button" className="main" onClick={copy}>
          Copy the link
        </button>
        <button type="button" className="quiet" onClick={onAgain}>
          Make another one
        </button>
        <span role="status" className="note">
          {said}
        </span>
      </p>
    </section>
  );
}

// what opens under the link, so that the therapist knows before the client does
function Reads({ emergency }: { emergency: string }) {
  return (
    <section className="invite-reads" aria-label="What your client will read">
      <h2>What your client will read</h2>
      <div>
        <p>
          <strong>{invites(null)}</strong>
        </p>
        <InvitationText therapist={null} emergency={emergency} />
      </div>
    </section>
  );
}
