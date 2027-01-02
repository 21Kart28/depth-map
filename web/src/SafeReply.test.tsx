import { render, screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import crisis from "../../src/depthmap/data/crisis_resources.json";
import { reads } from "./fakeServer";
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
  expect(screen.getByText(reads("988 Lifeline: call or text 988"))).toBeTruthy();
  expect(screen.getByText(reads("Crisis Text Line: text HOME to 741741"))).toBeTruthy();
});

test("911 and 988 come first as buttons, before anything there is to read", () => {
  const reply = {
    generated_by_model: false as const,
    paragraphs: ["This message was written in advance."],
    emergency: "If you are in danger now, call 911.",
    resources_intro: "",
    resources: [],
    closing: "",
  };
  render(<SafeReply reply={reply} />);
  const message = screen.getByRole("region", { name: "Message" });
  const [first, second, third] = screen.getAllByRole("link");
  expect(message.firstElementChild!.contains(first)).toBe(true);
  expect([first, second, third].map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
    ["Call 911", "tel:911"],
    ["Call 988", "tel:988"],
    ["Text 988", "sms:988"],
  ]);
});

test("every number and site can be tapped, and the words stay as they are", () => {
  const { emergency, resources } = crisis.locales["en-US"];
  const reply = {
    generated_by_model: false as const,
    paragraphs: [],
    emergency,
    resources_intro: "",
    resources,
    closing: "",
  };
  const { container } = render(<SafeReply reply={reply} />);
  const text = container.querySelector<HTMLElement>(".message-text")!;
  const lines = resources.map(({ name, contact }) => `${name}: ${contact}`);
  expect(text.textContent).toBe(emergency + lines.join(""));
  const links = within(text).getAllByRole("link").map((link) => [link.textContent, link.getAttribute("href")]);
  expect(links).toEqual([
    ["911", "tel:911"],
    ["988", "tel:988"],
    ["988lifeline.org", "https://988lifeline.org"],
    ["741741", "sms:741741"],
    ["1-800-799-7233", "tel:18007997233"],
    ["88788", "sms:88788"],
    ["1-800-422-4453", "tel:18004224453"],
    ["findahelpline.com", "https://findahelpline.com"],
  ]);
});
