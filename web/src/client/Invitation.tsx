import "./client.css";
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { AccountForm } from "../Account";
import { ApiError, type OpenInvitation, acceptInvitation, deleteMe, getInvitation, putName } from "../api";
import { accountName } from "../google";
import { CrisisButton } from "../shell/Crisis";
import type { Journal } from "../shell/useJournal";
import { Waiting } from "../Waiting";
import { CodeForm } from "./CodeForm";
import { AskAboutAi, CONSENT_VERSION } from "./Consent";
import { InvitationText, invites } from "./InvitationText";
import { keepInvitation, keptInvitation } from "./invited";

type Step = "read" | "ai" | "account" | "no" | "no ai";

type Props = { code: string; journal: Journal; onAccepted: () => void };

// What someone reads who opened a link from their therapist. Nothing is stored before the end, and
// each "no" has a page of its own that asks for no reason
export function Invitation({ code, journal, onAccepted }: Props) {
  const [invitation, setInvitation] = useState<OpenInvitation | null>(null);
  const [error, setError] = useState("");
  const [isShut, setShut] = useState(false);
  const [busy, setBusy] = useState(false);
  // whoever went to Google and came back has read all of it before
  const cameBack = keptInvitation() === code && journal.name !== null;
  const [step, setStep] = useState<Step>(cameBack ? "account" : "read");
  const [isNew, setNew] = useState(true);
  // the name the therapist will see. null until the person changes what stands there
  const [typed, setTyped] = useState<string | null>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const { name } = journal;
  const written = journal.me && !journal.me.username ? journal.me.answers : 0;

  function read() {
    setError("");
    getInvitation(code).then(setInvitation, (failure: Error) => {
      if (failure instanceof ApiError && failure.status === 404) setShut(true);
      else setError(failure.message);
    });
  }

  useEffect(read, [code]);

  useEffect(() => {
    document.title = "Invitation, Depth Map";
  }, []);

  const first = useRef(true);
  useEffect(() => {
    if (!first.current) {
      window.scrollTo(0, 0);
      title.current?.focus({ preventScroll: true });
    }
    first.current = false;
  }, [step]);

  async function run(step: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await step();
    } catch (failure) {
      setError((failure as Error).message);
      setBusy(false);
    }
  }

  // never the one for signing in: a therapist would not know who that is
  const shownName = typed ?? journal.me?.name ?? "";

  function accept(event: FormEvent) {
    event.preventDefault();
    run(async () => {
      if (shownName.trim() !== journal.me?.name) await putName(shownName.trim());
      await acceptInvitation(code, CONSENT_VERSION);
      keepInvitation(null);
      onAccepted();
    });
  }

  function agreed() {
    keepInvitation(code);
    setStep("account");
  }

  function no(which: Step) {
    keepInvitation(null);
    setStep(which);
  }

  const page = (heading: string, children: ReactNode) => (
    <div className="invitation">
      <header>
        <p className="brand">Depth Map</p>
        <CrisisButton />
      </header>
      <main>
        <h1 id="title" ref={title} tabIndex={-1}>
          {heading}
        </h1>
        {children}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
      </main>
    </div>
  );

  if (isShut) {
    return page(
      "This invitation is not open",
      <>
        <p>It may have been used or taken back, or be more than 7 days old.</p>
        <p>Ask your therapist for a new one.</p>
        <CodeForm />
      </>,
    );
  }

  if (!invitation) {
    return page(
      "Your invitation",
      error ? (
        <button type="button" className="outlined" onClick={read}>
          Try again
        </button>
      ) : (
        <div role="status">
          <Waiting what="account" />
        </div>
      ),
    );
  }

  const { therapist } = invitation;

  if (journal.isTherapist) {
    return page(
      "This invitation is for a client",
      <p>
        You are signed in as a therapist. Sign out first, or open the link in another browser.{" "}
        <a href="#clients">Back to your clients</a>
      </p>,
    );
  }

  if (step === "read") {
    return page(
      invites(therapist),
      <>
        <InvitationText therapist={therapist} emergency={invitation.emergency} />
        <div className="actions">
          <button type="button" className="outlined" onClick={() => setStep("ai")}>
            Go on
          </button>
          <button type="button" className="outlined" onClick={() => no("no")}>
            No, thank you
          </button>
        </div>
        <p className="note">
          <a href="#demo/as/maya/">See how it works, with made-up people</a>
        </p>
      </>,
    );
  }

  if (step === "ai") {
    return page("How your answers are read", <AskAboutAi therapist={therapist} onYes={agreed} onNo={() => no("no ai")} />);
  }

  if (step === "no" || step === "no ai") {
    // one that was made for this has nothing in it, so nothing is lost with it
    const isEmpty = journal.me?.answers === 0;
    return page(
      "That is fine",
      <>
        {name ? (
          <p>
            You are not connected. Your account is still here.{" "}
            {isEmpty ? (
              <button
                type="button"
                className="text"
                disabled={busy}
                onClick={() => run(() => deleteMe().then(journal.everythingDeleted))}
              >
                Delete it
              </button>
            ) : (
              <a href="#settings">Delete it under Settings</a>
            )}
          </p>
        ) : (
          step === "no" && <p>Nothing was stored.</p>
        )}
        {step === "no ai" && <p>Nothing was sent to the AI model. You can bring notes on paper instead.</p>}
        <p>
          {therapist} sees only that this invitation is not accepted, the same as if you had not opened it.
        </p>
        <p>You can close this page. If you change your mind, the link works for 7 days after it was made.</p>
        <button type="button" className="text" onClick={() => setStep("read")}>
          Back to the invitation
        </button>
      </>,
    );
  }

  if (name) {
    return page(
      `Answer questions for ${therapist}?`,
      <form className="account-form" onSubmit={accept}>
        <p>
          You are signed in as {accountName(name)}. {therapist} sees none of your answers until you
          share one.
        </p>
        <div className="field">
          <label htmlFor="shown-name">What does {therapist} call you?</label>
          <input
            id="shown-name"
            name="name"
            value={shownName}
            onChange={(event) => setTyped(event.target.value)}
            aria-describedby="shown-name-hint"
            autoComplete="off"
            maxLength={60}
            required
          />
          <p className="hint" id="shown-name-hint">
            For example your first name. It can be made up, as long as they know it is you.
          </p>
        </div>
        <div className="actions">
          <button type="submit" className="outlined" disabled={busy}>
            Accept the invitation
          </button>
          <button type="button" className="outlined" disabled={busy} onClick={() => no("no")}>
            No, thank you
          </button>
        </div>
      </form>,
    );
  }

  return page(
    isNew ? "Make an account" : "Sign in",
    <>
      <p>
        {isNew
          ? "With an account you can open your answers on any device."
          : "With the account you have here."}
        {written > 0 && ` What you have written in this browser moves into a new account. ${therapist} sees none of it until you share an answer.`}
      </p>
      <AccountForm
        key={String(isNew)}
        isNew={isNew}
        onDone={() => {
          if (isNew) journal.madeAccount();
          else journal.signedIn();
        }}
      />
      <div className="actions">
        <button type="button" className="text" onClick={() => setNew(!isNew)}>
          {isNew ? "I have an account" : "Make an account"}
        </button>
        <button type="button" className="text" onClick={() => no("no")}>
          No, thank you
        </button>
      </div>
    </>,
  );
}
