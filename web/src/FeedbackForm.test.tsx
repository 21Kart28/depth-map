import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { IN_DANGER } from "./crisis";
import { reads } from "./fakeServer";
import { FeedbackForm } from "./FeedbackForm";

afterEach(() => {
  vi.unstubAllGlobals();
});

function send(text: string) {
  render(<FeedbackForm />);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
}

test("sends the text and says it was saved", async () => {
  const fetch = vi.fn(async (_url: string, _init?: RequestInit) =>
    Response.json({}, { status: 201 }),
  );
  vi.stubGlobal("fetch", fetch);
  send("The Map confused me.");

  expect(screen.getByRole("button", { name: "Sending..." })).toHaveProperty("disabled", true);
  expect(await screen.findByText("Thanks, it was saved.")).toBeTruthy();
  expect(screen.getByText("Nobody reads these as they come in.")).toBeTruthy();
  expect(screen.getByText(reads(`${IN_DANGER} Outside the US`))).toBeTruthy();
  const body = JSON.parse(fetch.mock.calls[0][1]!.body as string);
  expect(body).toEqual({ text: "The Map confused me." });
});

test("keeps the text when it could not be sent", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  send("The Map confused me.");

  expect(await screen.findByText(/Could not reach the server/)).toBeTruthy();
  expect(screen.getByDisplayValue("The Map confused me.")).toBeTruthy();
});
