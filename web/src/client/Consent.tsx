import { useState } from "react";

// Stored with each connection, beside the day someone said yes. A change of what InvitationText or
// AskAboutAi says needs a new one, which Consent.test.tsx checks
export const CONSENT_VERSION = "2027-01-02";

type Props = { therapist: string; onYes: () => void; onNo: () => void };

// the second thing someone reads before they can accept an invitation
export function AskAboutAi({ therapist, onYes, onNo }: Props) {
  const [isTicked, setTicked] = useState(false);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onYes();
      }}
    >
      <p>
        Each answer goes to Anthropic, the company behind the AI model Claude. It sorts the answer
        into themes and checks for signs of danger. Anthropic usually deletes it within 30 days, and
        can keep it for up to 2 years if its safety system flags it.
      </p>
      <p>
        {therapist} gets an answer only if you share it. For some answers they also get a short AI
        wording of what you wanted, what the other person did and what you did, and quotes for and
        against a change.
      </p>
      <p>
        Your answers are kept in a database run by Neon. The person who runs this site can read them
        too. You can delete your answers here. That does not reach the copy at Anthropic.{" "}
        {/* in a tab of its own, or the way back would start at the first page again */}
        <a href="/privacy.html" target="_blank" rel="noopener">
          Privacy
        </a>
      </p>
      <label className="tick">
        <input type="checkbox" checked={isTicked} onChange={() => setTicked(!isTicked)} />
        <span>I agree that an AI model reads my answers.</span>
      </label>
      <div className="actions">
        <button type="submit" className="outlined" disabled={!isTicked}>
          Continue
        </button>
        <button type="button" className="outlined" onClick={onNo}>
          I would rather not
        </button>
      </div>
    </form>
  );
}
