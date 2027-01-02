import { type FormEvent, useId, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { Share } from "../api";
import { day } from "../kinds";
import { CrisisLines } from "../SafeReply";
import { CrisisButton } from "../shell/Crisis";
import { asEnd } from "./entries";
import { Told } from "./Told";
import type { Client } from "./useClient";

const MOST = 500;

// What the client wants to talk about, which the therapist reads first, and what they agreed last
// time. Unlike an answer, the line goes to the therapist by being sent. When the danger check stops
// it, Today shows the fixed reply in place of this
export function ForSession({ client, share }: { client: Client; share: Share }) {
  const { line } = client;
  // told: what the therapist will see, before the first thing a client shares
  const [step, setStep] = useState<"closed" | "told" | "open">("closed");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const result = useRef<HTMLDivElement>(null);
  const warning = useId();
  const { therapist, themes, next_session_on, agenda, agenda_at, unsent_agenda_at, agreed, agreed_at } = share;
  const isFirst = themes.length === 0 && !agenda && !unsent_agenda_at && !client.isTold;

  async function send(wanted: string | null) {
    setBusy(true);
    const reply = await client.sendLine(wanted);
    setBusy(false);
    if (!reply) return;
    if (reply.reason === "not_checked") return result.current?.focus();
    flushSync(() => setStep("closed"));
    button.current?.focus();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (text.trim()) send(text.trim());
  }

  function open() {
    client.dropLine();
    setText(agenda ?? "");
    setStep(isFirst ? "told" : "open");
  }

  return (
    <section className="for-session" aria-labelledby="for-session">
      <h2 id="for-session">{next_session_on ? `For your session on ${day(next_session_on)}` : "For your next session"}</h2>
      {step === "told" && (
        <Told
          therapist={therapist}
          first="line"
          disabled={false}
          onYes={() => {
            client.setTold();
            setStep("open");
          }}
          onNo={() => setStep("closed")}
        />
      )}
      {step === "open" && (
        <form onSubmit={submit}>
          <label htmlFor="line">What I want to talk about</label>
          <textarea
            id="line"
            rows={3}
            maxLength={MOST}
            value={text}
            autoFocus
            aria-describedby={warning}
            onChange={(event) => setText(event.target.value)}
          />
          <p id={warning}>
            {therapist} sees this line whatever themes you share. An AI model checks it first.{" "}
            <strong>
              If the check marks it as a sign of danger, {therapist} does not get it and nobody is told.
              Say that in person, or use the <CrisisButton className="text">crisis lines</CrisisButton>.
            </strong>{" "}
            {therapist} may not open it until just before your session.
          </p>
          <div className="actions">
            <button type="submit" className="outlined" disabled={busy || !text.trim()}>
              {busy ? "Sending..." : `Send to ${therapist}`}
            </button>
            <button type="button" className="quiet" disabled={busy} onClick={() => setStep("closed")}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {step === "closed" && (
        <div className="line-to-send">
          <h3>What I want to talk about</h3>
          {unsent_agenda_at && (
            <p>
              Your line of {day(unsent_agenda_at)} was not sent to {asEnd(therapist)} If you want them to
              know, tell them yourself. <CrisisButton className="text">Crisis lines</CrisisButton>
            </p>
          )}
          {agenda && (
            <>
              <blockquote>{agenda}</blockquote>
              <p className="note">
                {therapist} can read this. You sent it on {day(agenda_at!)}.
              </p>
            </>
          )}
          <div className="actions">
            <button ref={button} type="button" className="text" disabled={busy} onClick={open}>
              {agenda ? "Change it" : "Add a line"}
            </button>
            {agenda && (
              <button type="button" className="text" disabled={busy} onClick={() => send(null)}>
                Take it back
              </button>
            )}
          </div>
        </div>
      )}
      <div role="status">
        {line?.sent && <p>Sent.</p>}
        {line?.reason === "cleared" && <p>{therapist} no longer has a line from you.</p>}
      </div>
      <div ref={result} tabIndex={-1} className="not-sent">
        {line?.reason === "not_checked" && (
          <>
            <p>
              This line was not sent, because it could not be checked. Bring it to the session
              yourself.{agenda && ` ${therapist} still has the line from before.`}
            </p>
            {line.lines && <CrisisLines help={line.lines} />}
          </>
        )}
      </div>
      {agreed && (
        <div className="agreed">
          <h3>Agreed last time</h3>
          <blockquote>{agreed}</blockquote>
          <p className="note">
            {therapist} noted this on {day(agreed_at!)}. If you remember it differently, say so.
          </p>
        </div>
      )}
    </section>
  );
}
