import { render } from "@testing-library/react";
import { expect, test } from "vitest";
import { AskAboutAi, CONSENT_VERSION } from "./Consent";
import { InvitationText } from "./InvitationText";

// one line for each text that people agreed to. Add one, and never change an old one
const TEXTS: Record<string, string> = {
  "2027-01-02": "ebffe67bdfb7",
};

test("a text that people agree to has a version of its own", async () => {
  const { container } = render(
    <>
      <InvitationText therapist="Dr. Ortiz" emergency="Call 911." />
      <AskAboutAi therapist="Dr. Ortiz" onYes={() => {}} onNo={() => {}} />
    </>,
  );
  const sum = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(container.textContent!)));
  const digest = [...sum.slice(0, 6)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  expect({ [CONSENT_VERSION]: digest }).toEqual({ [CONSENT_VERSION]: TEXTS[CONSENT_VERSION] });
});
