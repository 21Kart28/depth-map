import type { Readers } from "./api";

export const IN_DANGER =
  "In the US, call 911 if you are in danger right now, or call or text 988 at any hour.";

export function Notice({ readers }: { readers?: Readers }) {
  const { provider, risk_check } = readers ?? {};
  return (
    <div className="notice">
      {provider === "fake" && (
        <p>
          A keyword program instead of an AI model writes the replies, so the themes are rough and
          the reflection is a placeholder.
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
        This is a demo, so type made-up answers only. It is not a medical device and does not
        diagnose, treat, or replace care from a licensed professional. Nobody reads answers as they
        come in. {IN_DANGER}
      </p>
    </div>
  );
}
