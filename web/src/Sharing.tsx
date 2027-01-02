import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  type MySharing,
  type NewShare,
  type Share,
  type TherapistMap,
  type ThemeChoice,
  deleteShare,
  getSharePreview,
  getSharing,
  isUnknownToken,
  postShare,
  putShare,
} from "./api";
import { answers, day } from "./kinds";
import codebook from "./labels.json";
import { SharedMap } from "./SharedMap";

// token: a made-up patient of the demo. Without it the browser's own account asks.
// written: how many answers the person has, because a new answer can bring a new theme.
// on: sharing is turned on for this person, so the heading is there before the server answers
type Props = { token?: string; written?: number; on: boolean; onLost: () => void };

export function Sharing({ token, written, on, onLost }: Props) {
  const [mine, setMine] = useState<MySharing | null>(null);
  const [ticked, setTicked] = useState<string[]>([]);
  // the server gives the code once, so it is gone from here after a reload too
  const [made, setMade] = useState<NewShare | null>(null);
  // the invite whose themes are being changed, with the boxes as they are ticked now
  const [changing, setChanging] = useState<{ id: string; themes: string[] } | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ id: string; shared: TherapistMap } | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);

  const labels = new Map(mine?.choices.map((choice) => [choice.id, choice.label]));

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

  // the list is read again after each change, and a preview from before it is no longer true
  function change(step: () => Promise<void>) {
    return run(async () => {
      await step();
      setPreview(null);
      setMine(await getSharing(token));
    });
  }

  function invite(event: FormEvent) {
    event.preventDefault();
    change(async () => {
      setMade(await postShare(ticked, token));
      setTicked([]);
    });
  }

  function save(event: FormEvent) {
    event.preventDefault();
    change(async () => {
      await putShare(changing!.id, changing!.themes, token);
      setChanging(null);
    });
  }

  function takeBack(id: string) {
    change(async () => {
      await deleteShare(id, token);
      if (made?.id === id) setMade(null);
      keep();
    });
  }

  function see(share: Share) {
    run(async () => setPreview({ id: share.id, shared: await getSharePreview(share.id, token) }));
  }

  function startChange(share: Share) {
    // a theme whose answers were all deleted is still in the invite, and the server would refuse it
    setChanging({ id: share.id, themes: share.themes.filter((id) => labels.has(id)) });
  }

  function keep() {
    setAsking(null);
    heading.current?.focus();
  }

  useEffect(() => {
    run(async () => setMine(await getSharing(token)));
  }, [written]);

  const names = (ids: string[]) =>
    ids.map((id) => labels.get(id) ?? (codebook as Record<string, string>)[id] ?? id).join(", ");

  // with sharing turned off, someone who never shared has nothing to see or to take back here
  const nothing = mine ? !mine.allowed && !mine.shares.length && !mine.views.length : !on;
  if (nothing) return null;

  return (
    <section aria-label="Sharing" className="sharing">
      <h2 id="sharing" ref={heading} tabIndex={-1}>
        Sharing with a therapist
      </h2>
      <p>
        You pick the themes a therapist can see. An answer is shared only if every theme on it is
        ticked. An answer that was flagged for danger is never shared.
      </p>
      {mine && !mine.allowed && (
        <p>
          Sharing is turned off here for now, so no new invite can be made. What you shared before
          is still shared until you take it back.
        </p>
      )}
      {mine && (
        <>
          {mine.shares.length > 0 && <h3>Your invites</h3>}
          <ul className="shares">
            {mine.shares.map((share) => (
              <li key={share.id}>
                <p>{share.therapist ?? "Code not used yet"}</p>
                <p className="note">
                  {names(share.themes)}. That shows {answers(share.answers)} now.
                  {share.expires_at && ` The code works until ${day(share.expires_at)}.`}
                </p>
                {changing?.id !== share.id && asking !== share.id && (
                  <div className="choices">
                    <button type="button" className="outlined" disabled={busy} onClick={() => see(share)}>
                      See what they see
                    </button>
                    <button type="button" className="outlined" onClick={() => startChange(share)}>
                      Change
                    </button>
                    <button type="button" className="outlined" onClick={() => setAsking(share.id)}>
                      Take back access
                    </button>
                  </div>
                )}
                {changing?.id === share.id && (
                  <form onSubmit={save}>
                    <Ticks
                      legend="Themes in this invite"
                      choices={mine.choices}
                      ticked={changing.themes}
                      onChange={(themes) => setChanging({ id: share.id, themes })}
                    />
                    <div className="choices">
                      <button type="submit" disabled={busy || changing.themes.length === 0}>
                        Save
                      </button>
                      <button type="button" className="outlined" onClick={() => setChanging(null)}>
                        Cancel
                      </button>
                    </div>
                  </form>
                )}
                {asking === share.id && (
                  <div role="group" aria-label="Are you sure?" className="sure">
                    <p id="sure-share">
                      {share.therapist ?? "Whoever has the code"} will see nothing of yours from
                      then on. To share again you make a new invite.
                    </p>
                    <div className="choices">
                      {/* the focus starts on the answer that does no harm */}
                      <button type="button" className="outlined" aria-describedby="sure-share" autoFocus onClick={keep}>
                        Keep sharing
                      </button>
                      <button type="button" className="danger" disabled={busy} onClick={() => takeBack(share.id)}>
                        Take back access
                      </button>
                    </div>
                  </div>
                )}
                {preview?.id === share.id && (
                  <div className="map preview">
                    <div className="map-intro">
                      <h3>What {share.therapist ?? "a therapist with the code"} sees</h3>
                      <button type="button" className="text" onClick={() => setPreview(null)}>
                        Close
                      </button>
                    </div>
                    <SharedMap shared={preview.shared} />
                  </div>
                )}
              </li>
            ))}
          </ul>

          <details>
            <summary>Who looked ({mine.views.length})</summary>
            <p className="hint">
              Each time a therapist opens your Map it is written here, with the themes they could
              see then. The list holds the newest 100.
            </p>
            <ul className="shares">
              {mine.views.map((view, n) => (
                <li key={n}>
                  {view.therapist},{" "}
                  {new Date(view.viewed_at).toLocaleString("en-US", {
                    month: "short",
                    day: "numeric",
                    hour: "numeric",
                    minute: "2-digit",
                  })}
                  : {names(view.themes)}
                </li>
              ))}
            </ul>
          </details>

          {mine.allowed && (
            <>
              {mine.choices.length === 0 ? (
                <p className="hint">There is no theme to share yet. Themes come with your answers.</p>
              ) : (
                <form onSubmit={invite}>
                  <Ticks
                    legend="Themes for a new invite"
                    choices={mine.choices}
                    ticked={ticked}
                    onChange={setTicked}
                  />
                  <button type="submit" disabled={busy || ticked.length === 0}>
                    Make an invite
                  </button>
                </form>
              )}
              {/* always on the page, or a screen reader would not read out what appears in it */}
              <div role="status">
                {made && (
                  <>
                    <p>
                      Give this code to your therapist. It is shown only now, and it works until{" "}
                      {day(made.expires_at!)}.
                    </p>
                    <p className="code">{made.code}</p>
                  </>
                )}
              </div>
            </>
          )}
        </>
      )}
      <p role="status">{message}</p>
    </section>
  );
}

function Ticks(props: {
  legend: string;
  choices: ThemeChoice[];
  ticked: string[];
  onChange: (ticked: string[]) => void;
}) {
  const { ticked, onChange } = props;
  return (
    <fieldset className="ticks">
      <legend>{props.legend}</legend>
      {props.choices.map(({ id, label, answers: count }) => (
        <label key={id}>
          <input
            type="checkbox"
            checked={ticked.includes(id)}
            onChange={() => onChange(ticked.includes(id) ? ticked.filter((other) => other !== id) : [...ticked, id])}
          />
          {label} <span className="note">{answers(count)}</span>
        </label>
      ))}
    </fieldset>
  );
}
