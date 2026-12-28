import type { Readers } from "./api";
import { Linked } from "./Linked";

export const IN_DANGER =
  "In the US, call 911 if you are in danger right now, or call or text 988 at any hour.";

// the last line of crisis_resources.json, word for word
const OUTSIDE_US =
  "Outside the US: call your local emergency number, or find a crisis line at findahelpline.com";

// helpShown: the full list of crisis lines is right beside this
type Props = { readers?: Readers; helpShown?: boolean };

export function Notice({ readers, helpShown }: Props) {
  const { provider, risk_check } = readers ?? {};
  return (
    <div className="notice">
      {provider === "fake" && (
        <p>
          A keyword program instead of an AI model writes the replies.
          {risk_check === "anthropic" &&
            " While this month's budget lasts, your answer is also sent to Anthropic, whose AI model only checks it for signs that someone may be in danger."}
          {risk_check === "local" &&
            " An open AI model, hosted by the person who runs this site, checks your answer for signs that someone may be in danger."}
        </p>
      )}
      {provider === "anthropic" && (
        <p>Your answer is sent to Anthropic, whose AI model writes the reply.</p>
      )}
      {provider === "local" && (
        <p>An open AI model, hosted by the person who runs this site, writes the reply.</p>
      )}
      <p>
        This is not a medical device and does not diagnose, treat, or replace care from a licensed
        professional. Nobody reads answers as they come in.
      </p>
      {!helpShown && (
        <>
          <p>
            <Linked text={IN_DANGER} />
          </p>
          <p>
            <Linked text={OUTSIDE_US} />
          </p>
        </>
      )}
    </div>
  );
}
