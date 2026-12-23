import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { FeedbackForm } from "./FeedbackForm";

afterEach(() => {
  vi.unstubAllGlobals();
});

function send(text: string) {
  render(<FeedbackForm clientId="a" />);
  fireEvent.change(screen.getByRole("textbox"), { target: { value: text } });
  fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));
}

test("sends the text and says it was saved", async () => {
  const fetch = vi.fn(async (_url: string, _init?: RequestInit) =>
    Response.json({}, { status: 201 }),
  );
  vi.stubGlobal("fetch", fetch);
  send("The Map confused me.");

  expect(await screen.findByText("Thanks, it was saved.")).toBeTruthy();
  const body = JSON.parse(fetch.mock.calls[0][1]!.body as string);
  expect(body).toEqual({ client_id: "a", text: "The Map confused me." });
});

test("keeps the text when it could not be sent", async () => {
  vi.stubGlobal("fetch", async () => {
    throw new TypeError("Failed to fetch");
  });
  send("The Map confused me.");

  expect(await screen.findByText(/Could not reach the server/)).toBeTruthy();
  expect(screen.getByDisplayValue("The Map confused me.")).toBeTruthy();
});
