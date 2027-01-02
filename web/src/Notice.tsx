import type { Readers } from "./api";
import { IN_DANGER } from "./crisis";
import { Linked } from "./Linked";
import { CrisisButton } from "./shell/Crisis";

// under every box someone may write about danger in
export function CrisisLine() {
  return (
    <div className="crisis-line">
      <Linked text={IN_DANGER} />{" "}
      <CrisisButton className="text">Outside the US</CrisisButton>
    </div>
  );
}

// what happens to an answer, in the words of the program that reads it
export function Notice({ readers: { provider, risk_check } }: { readers: Readers }) {
  return (
    <p className="notice">
      {provider === "fake" && "A keyword program instead of an AI model writes the replies. "}
      {provider === "fake" &&
        risk_check === "anthropic" &&
        "While this month's budget lasts, your answer is also sent to Anthropic, whose AI model only checks it for signs that someone may be in danger. "}
      {provider === "fake" &&
        risk_check === "local" &&
        "An open AI model, hosted by the person who runs this site, checks your answer for signs that someone may be in danger. "}
      {provider === "anthropic" &&
        "Your answer is sent to Anthropic, whose AI model writes the reply. "}
      {provider === "local" &&
        "An open AI model, hosted by the person who runs this site, writes the reply. "}
      Nobody reads answers as they come in. This is not a medical device.
    </p>
  );
}
