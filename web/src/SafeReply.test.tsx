import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { SafeReply } from "./SafeReply";

test("shows the fixed text and every crisis line", () => {
  const reply = {
    generated_by_model: false as const,
    paragraphs: ["This message was written in advance.", "Your entry is saved."],
    emergency: "If you are in danger now, call 911.",
    resources_intro: "You can reach a person at any hour of the day:",
    resources: [
      { name: "988 Lifeline", contact: "call or text 988" },
      { name: "Crisis Text Line", contact: "text HOME to 741741" },
    ],
    closing: "Nothing more is asked of you.",
  };
  render(<SafeReply reply={reply} />);
  expect(screen.getByText("This message was written in advance.")).toBeTruthy();
  expect(screen.getByText("988 Lifeline: call or text 988")).toBeTruthy();
  expect(screen.getByText("Crisis Text Line: text HOME to 741741")).toBeTruthy();
});
