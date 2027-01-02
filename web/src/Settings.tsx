import { WhatIsStored } from "./About";
import { FeedbackForm } from "./FeedbackForm";
import { GoogleSettings, accountName } from "./google";
import { InviteCode } from "./InviteCode";
import { NameSetting } from "./NameSetting";
import { SELF_SERVE } from "./selfServe";
import { Section } from "./shell/Section";
import type { Journal } from "./shell/useJournal";
import { ThemeButton } from "./ThemeButton";
import { YourData } from "./YourData";

type Props = { journal: Journal; onAccount: (form: "new" | "sign in") => void };

export function Settings({ journal, onAccount }: Props) {
  const { me, name, signedOut, busy, reload } = journal;

  return (
    // an answer on its way would be stored again under a new guest after a delete
    <fieldset disabled={busy !== null} className="settings">
      {!signedOut && (
        <Section title="Account">
          {name ? (
            <>
              <p>Signed in as {accountName(name)}.</p>
              {me && (journal.side === "therapist" || journal.side === "client") && (
                <NameSetting
                  name={me.name ?? name}
                  whom={journal.side === "therapist" ? "Your clients" : "Your therapist"}
                  onSaved={reload}
                />
              )}
              <div className="actions">
                <button type="button" className="outlined" onClick={journal.leave}>
                  Sign out
                </button>
              </div>
              <GoogleSettings onLost={reload} />
            </>
          ) : (
            <>
              <p>
                You are here without an account. Only this browser can open your answers.
              </p>
              <div className="actions">
                <button
                  type="button"
                  className="outlined"
                  disabled={journal.noAccount}
                  onClick={() => onAccount("new")}
                >
                  Make an account
                </button>
                <button
                  type="button"
                  className="outlined"
                  disabled={journal.noAccount}
                  onClick={() => onAccount("sign in")}
                >
                  Sign in
                </button>
              </div>
            </>
          )}
        </Section>
      )}
      {!signedOut &&
        (me === undefined ? (
          <Section title="Your data">
            <p>What is stored about you shows here once the server answers.</p>
          </Section>
        ) : (
          <YourData
            me={me}
            side={journal.side}
            onAnswersDeleted={journal.allAnswersDeleted}
            onEverythingDeleted={journal.everythingDeleted}
            onLost={reload}
          />
        ))}
      <WhatIsStored readers={journal.readers} side={journal.side} />
      <Section title="Appearance">
        <ThemeButton />
      </Section>
      {/* a model writes back only in the journal */}
      {(journal.side === "journal" || SELF_SERVE) && (
        <InviteCode me={me} offline={journal.offline && !signedOut} onTried={reload} />
      )}
      <Section title="Feedback">
        <FeedbackForm key={journal.people} />
      </Section>
      <Section title="About">
        <p>
          Depth Map does not diagnose, treat or assess risk, and it does not replace care from a
          licensed professional. No clinician has reviewed it. Depth here means how often something
          comes up.
        </p>
        <p>
          <a href="#demo">The demo, with made-up people</a>
        </p>
        <p>
          <a href="https://github.com/21Kart28/depth-map">Code on GitHub</a>
        </p>
      </Section>
    </fieldset>
  );
}
