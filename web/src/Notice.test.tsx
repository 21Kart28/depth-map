import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { WhatIsStored } from "./About";
import { IN_DANGER } from "./crisis";
import { CrisisLine, Notice } from "./Notice";

test("says when no AI model is behind the replies", () => {
  render(<Notice readers={{ provider: "fake", risk_check: null }} />);
  expect(screen.getByText(/keyword program instead of an AI model/)).toBeTruthy();
  expect(screen.queryByText(/Anthropic|open AI model/)).toBeNull();
});

test("says when a model checks answers that a keyword program replies to", () => {
  const { rerender } = render(<Notice readers={{ provider: "fake", risk_check: "anthropic" }} />);
  expect(screen.getByText(/keyword program instead of an AI model/)).toBeTruthy();
  expect(screen.getByText(/also sent to Anthropic, whose AI model only checks/)).toBeTruthy();
  rerender(<Notice readers={{ provider: "fake", risk_check: "local" }} />);
  expect(screen.getByText(/open AI model, hosted by the person who runs this site/)).toBeTruthy();
  expect(screen.queryByText(/Anthropic/)).toBeNull();
});

test("says when a model writes the replies", () => {
  const { rerender } = render(
    <Notice readers={{ provider: "anthropic", risk_check: "anthropic" }} />,
  );
  expect(screen.getByText(/is sent to Anthropic, whose AI model writes/)).toBeTruthy();
  rerender(<Notice readers={{ provider: "local", risk_check: "local" }} />);
  expect(screen.getByText(/open AI model.*writes the reply/)).toBeTruthy();
});

test("the emergency numbers can be tapped", () => {
  const { container } = render(<CrisisLine />);
  expect(container.textContent).toBe(`${IN_DANGER} Outside the US`);
  const links = screen.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(links).toEqual(["tel:911", "tel:988"]);
});

test("deleting is not said to reach what Anthropic got, whatever it was sent for", () => {
  const { rerender } = render(<WhatIsStored side="journal" readers={{ provider: "fake", risk_check: "anthropic" }} />);
  expect(screen.getByText(/does not reach what was sent to Anthropic/)).toBeTruthy();
  rerender(<WhatIsStored side="journal" readers={{ provider: "fake", risk_check: null }} />);
  expect(screen.queryByText(/does not reach what was sent to Anthropic/)).toBeNull();
});
