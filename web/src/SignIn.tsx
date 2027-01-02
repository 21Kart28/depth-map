import { useEffect, useState } from "react";
import { AccountForm } from "./Account";
import { CodeForm } from "./client/CodeForm";
import type { GoogleReturn } from "./google";
import { SELF_SERVE } from "./selfServe";
import { savedSession } from "./session";
import { TITLE } from "./shell/address";
import { CrisisButton } from "./shell/Crisis";
import type { Journal } from "./shell/useJournal";

type Props = { journal: Journal; google: GoogleReturn };
// what the form is for. "own" is an account for a journal
type Form = "sign in" | "therapist" | "own";

export function SignIn({ journal, google }: Props) {
  const [form, setForm] = useState<Form>("sign in");
  // an account whose sign-in ended since the last visit
  const ended = savedSession()?.username ?? undefined;
  const isNew = form !== "sign in";

  // someone who signs out comes from a screen with a name of its own
  useEffect(() => {
    document.title = "Sign in, Depth Map";
  }, []);

  return (
    <div className="sign-in">
      <header>
        <a className="brand" href="#">
          Depth Map
        </a>
        <CrisisButton />
      </header>
      <main>
        <h1 id={TITLE} tabIndex={-1}>
          {form === "therapist" ? "Make a therapist's account" : isNew ? "Make an account" : "Sign in"}
        </h1>
        {form === "sign in" && (
          <p className="lead">Therapists see what clients share. Clients see their own answers.</p>
        )}
        {form === "therapist" && (
          <p className="lead">For licensed or supervised clinicians. This site does not check that.</p>
        )}
        {form === "therapist" && !journal.sharing && (
          <p className="lead">
            Inviting real clients is switched off. Before that can change, a clinician and a lawyer
            have to review it, and the companies that store or read the answers have to agree to
            handle health records.
            You can make the account, and try everything in <a href="#demo">the demo</a>.
          </p>
        )}
        <p role="status" className="farewell">
          {google.state === "working" ? "Signing you in with Google..." : journal.farewell}
        </p>
        {google.state === "failed" && (
          <p role="alert" className="error">
            {google.error}
          </p>
        )}
        {ended && <p>Your sign-in has ended. It lasts 30 days.</p>}
        <AccountForm
          key={form}
          isNew={isNew}
          forTherapist={form === "therapist"}
          name={ended}
          onDone={isNew ? journal.madeAccount : journal.signedIn}
        />
        {isNew ? (
          <button type="button" className="text swap" onClick={() => setForm("sign in")}>
            I have an account
          </button>
        ) : (
          <div className="ways">
            <section aria-labelledby="invited">
              <h2 id="invited">You have an invitation</h2>
              <p className="note">Open the link your therapist gave you, or type the code.</p>
              <CodeForm />
            </section>
            <section aria-labelledby="new-here">
              <h2 id="new-here">You are a therapist and new here</h2>
              <p>
                <a href="#demo">Open the demo</a>, or{" "}
                <button type="button" className="text" onClick={() => setForm("therapist")}>
                  make an account
                </button>
                .
              </p>
            </section>
            {SELF_SERVE && (
              <section aria-labelledby="own">
                <h2 id="own">You want to answer for yourself</h2>
                <p>
                  <button type="button" className="text" onClick={journal.goOnAsGuest}>
                    Try it without an account
                  </button>{" "}
                  or{" "}
                  <button type="button" className="text" onClick={() => setForm("own")}>
                    make your own account
                  </button>
                  . No therapist is part of it.
                </p>
              </section>
            )}
          </div>
        )}
        <p className="notice">
          An AI model reads the answers. The person who runs this site can read them too. This is not
          therapy. <a href="/privacy.html">Privacy</a>
        </p>
      </main>
    </div>
  );
}
