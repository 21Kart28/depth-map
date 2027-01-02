import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import resources from "../../../src/depthmap/data/crisis_resources.json";
import fixed from "../../../src/depthmap/data/safe_response.json";
import { App } from "../App";
import { CRISIS } from "../crisis";
import { fillInBrowser, reads } from "../fakeServer";
import { chooseGuest } from "../session";
import { SCREENS } from "./address";

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("the list in the page is the server's, word for word", () => {
  const { emergency, resources: lines } = resources.locales["en-US"];
  expect(CRISIS).toEqual({
    emergency,
    resources_intro: fixed.locales["en-US"].resources_intro,
    resources: lines.map(({ name, contact }) => ({ name, contact })),
  });
});

// the button and the list on it, while the server does not answer
function opensTheList() {
  const buttons = screen.getAllByRole("button", { name: "Crisis lines" });
  expect(buttons).toHaveLength(1);
  fireEvent.click(buttons[0]);
  const dialog = within(screen.getByRole("dialog", { name: "Crisis lines" }));
  const links = dialog.getAllByRole("link").map((link) => link.getAttribute("href"));
  expect(links.slice(0, 3)).toEqual(["tel:911", "tel:988", "sms:988"]);
  const { name, contact } = CRISIS.resources.at(-1)!;
  expect(dialog.getByText(reads(`${name}: ${contact}`))).toBeTruthy();
  fireEvent.click(dialog.getByRole("button", { name: "Close" }));
  expect(screen.queryByRole("dialog")).toBeNull();
}

test("the crisis lines open from the sign-in screen while the server sleeps", () => {
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  render(<App />);
  opensTheList();
});

test.each(SCREENS.map(({ id }) => id))("the crisis lines open from every screen: %s", (id) => {
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  chooseGuest(true);
  history.replaceState(null, "", `/#${id}`);
  render(<App />);
  opensTheList();
});
