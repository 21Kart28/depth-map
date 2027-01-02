import { type FormEvent, useEffect, useRef, useState } from "react";
import {
  ApiError,
  type Patient,
  type TherapistMap,
  deletePatient,
  getPatientMap,
  getPatients,
  postPatient,
} from "./api";
import { day } from "./kinds";
import { Linked } from "./Linked";
import { IN_DANGER } from "./Notice";
import { SharedMap } from "./SharedMap";

// how often the page asks whether each person still shares
const EVERY = 10_000;

const status = (failure: unknown) => (failure instanceof ApiError ? failure.status : 0);
// 401: the token has ended. 403: this is no therapist. Either way nothing may stay on the page
const isRefused = (failure: unknown) => [401, 403].includes(status(failure));

// token: a made-up therapist of the demo. Without it the browser's own account asks
type Props = { token?: string; onLost: () => void };

export function Therapist({ token, onLost }: Props) {
  const [patients, setPatients] = useState<Patient[] | null>(null);
  // the person whose Map is open or on its way, as the list had them at that moment
  const [picked, setPicked] = useState<Patient | null>(null);
  // the only place a shared Map is kept
  const [shared, setShared] = useState<TherapistMap | null>(null);
  const [gone, setGone] = useState("");
  const [error, setError] = useState("");
  const [mapError, setMapError] = useState("");
  // the last try to get the list failed, so the page does not know who still shares
  const [unchecked, setUnchecked] = useState(false);
  const [busy, setBusy] = useState(false);
  // for the timer, which would go on seeing the person who was open when it started
  const open = useRef(picked);
  open.current = picked;
  // these go up with each request, so that a reply that comes in late changes nothing
  const lists = useRef(0);
  // how many tries in a row could not get the list
  const misses = useRef(0);
  const maps = useRef(0);

  function close(message = "") {
    maps.current++;
    open.current = null;
    setPicked(null);
    setShared(null);
    setMapError("");
    setGone(message);
  }

  function failed(failure: unknown) {
    if (isRefused(failure)) {
      close();
      setPatients(null);
    }
    setError((failure as Error).message);
    if (status(failure) === 401) onLost();
  }

  async function list() {
    const read = ++lists.current;
    let next: Patient[];
    try {
      next = await getPatients(token);
    } catch (failure) {
      if (isRefused(failure)) return failed(failure);
      setUnchecked(true);
      // after one miss the Map stays, after two the person may have taken it back long ago
      if (++misses.current >= 2) close();
      return;
    }
    if (read !== lists.current) return;
    misses.current = 0;
    setUnchecked(false);
    setPatients(next);
    const was = open.current;
    if (!was) return;
    const now = next.find((patient) => patient.share_id === was.share_id);
    // in the same step as the new list, so the Map is gone before the page is drawn again
    if (!now) close(`${was.name} no longer shares with you, so their Map is off this page.`);
    else if (now.changed_at !== was.changed_at) show(now);
  }

  async function show(patient: Patient) {
    const read = ++maps.current;
    open.current = patient;
    setPicked(patient);
    // the Map from before may hold themes that are no longer shared
    setShared(null);
    setMapError("");
    setGone("");
    try {
      const next = await getPatientMap(patient.share_id, token);
      if (read === maps.current) setShared(next);
    } catch (failure) {
      if (read !== maps.current) return;
      if (status(failure) === 404) {
        close(`${patient.name} no longer shares with you.`);
        list();
      } else if (isRefused(failure)) {
        failed(failure);
      } else {
        setMapError((failure as Error).message);
      }
    }
  }

  async function accept(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const code = new FormData(form).get("code") as string;
    setBusy(true);
    setError("");
    try {
      const patient = await postPatient(code, token);
      form.reset();
      show(patient);
      list();
    } catch (failure) {
      failed(failure);
    }
    setBusy(false);
  }

  async function letGo(patient: Patient) {
    const sure = `Take ${patient.name} off your list? To see their Map again you need a new code from them.`;
    if (!window.confirm(sure)) return;
    close();
    try {
      await deletePatient(patient.share_id, token);
    } catch (failure) {
      failed(failure);
    }
    list();
  }

  useEffect(() => {
    list();
    const timer = setInterval(list, EVERY);
    window.addEventListener("focus", list);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", list);
    };
  }, []);

  return (
    <>
      <section aria-label="People who share with you" className="ask">
        <div>
          <h2>People who share with you</h2>
          {patients?.length === 0 && (
            <p className="hint">
              Nobody yet. A person makes an invite on their own page and gives you the code.
            </p>
          )}
          <ul className="patients">
            {patients?.map((patient) => (
              <li key={patient.share_id}>
                <button
                  type="button"
                  className="chip"
                  aria-pressed={picked?.share_id === patient.share_id}
                  onClick={() => show(patient)}
                >
                  {patient.name}
                </button>
                <span className="note">
                  {patient.made_up && "made up, "}
                  {patient.themes === 1 ? "1 theme" : `${patient.themes} themes`}, since{" "}
                  {day(patient.shared_since)}
                </span>
              </li>
            ))}
          </ul>
          <form className="account-form" onSubmit={accept}>
            <label htmlFor="share-code">Invite code from a person</label>
            <input id="share-code" name="code" autoComplete="off" spellCheck={false} maxLength={64} required />
            <button type="submit" className="outlined" disabled={busy}>
              Use the code
            </button>
          </form>
          {error && <p role="alert">{error}</p>}
        </div>
        <div className="notice">
          <p>
            You see only what a person chose to share. There may be more that is not on this page.
          </p>
          <p>
            This page does not show whether an answer was flagged for danger. Nobody watches this
            page, and it sends no alerts.
          </p>
          <p>
            <Linked text={IN_DANGER} />
          </p>
        </div>
      </section>
      <section aria-label="Shared Map" className="map">
        {/* always on the page, or a screen reader would not read out what appears in it */}
        <p role="status">
          {gone}
          {unchecked && " The page could not ask who still shares with you. It tries again every 10 seconds."}
        </p>
        {!picked && (
          <p className="hint">Pick a person to open their Map. They can see each time you do.</p>
        )}
        {picked && (
          <>
            <div className="map-intro">
              <div>
                <h2>
                  {picked.name}
                  {picked.made_up && <small className="made-up-note">, made up</small>}
                </h2>
                <p>Only what {picked.name} chose to share. They can see each time you open it.</p>
              </div>
              <button type="button" className="text" onClick={() => letGo(picked)}>
                Take off my list
              </button>
            </div>
            {shared && <SharedMap shared={shared} />}
            {mapError && (
              <p role="alert">
                {mapError}{" "}
                <button type="button" className="text" onClick={() => show(picked)}>
                  Try again
                </button>
              </p>
            )}
            {!shared && !mapError && <p className="hint">Loading...</p>}
          </>
        )}
      </section>
    </>
  );
}
