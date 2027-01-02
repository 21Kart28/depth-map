import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { fakeServer, refuse } from "../fakeServer";

vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "123.apps.googleusercontent.com");
const { GoogleSettings } = await import("./GoogleSettings");
const { setAdding } = await import("./adding");

const onLost = vi.fn();
const DONE = () => new Response(null, { status: 204 });
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const BACK = { purpose: "add" as const, code: "c", verifier: "v" };

function open(google: boolean, password: boolean, answers: Parameters<typeof fakeServer>[0] = {}) {
  const server = fakeServer({
    "GET /me/google": () => Response.json({ google, password }),
    "POST /me/google": DONE,
    "DELETE /me/google": DONE,
    ...answers,
  });
  server.remember({ token: "karts", username: "kart" });
  render(<GoogleSettings onLost={onLost} />);
  return server;
}

function type(password: string) {
  const field = screen.getByLabelText("Password");
  fireEvent.change(field, { target: { value: password } });
  fireEvent.submit(field.closest("form")!);
}

beforeEach(() => onLost.mockClear());

afterEach(() => {
  act(() => setAdding(null));
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("an account without Google can connect it", async () => {
  open(false, true);
  expect(await screen.findByText(/^Not connected\./)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Continue with Google" })).toBeTruthy();
});

test("connecting takes the password, and a typing mistake keeps the code", async () => {
  let isRight = false;
  const server = open(false, true, {
    "POST /me/google": () => (isRight ? DONE() : refuse(403, "wrong_password")),
  });
  act(() => setAdding(BACK));
  await screen.findByLabelText("Password");
  type("wrong");
  expect((await screen.findByRole("alert")).textContent).toBe("That password is not right.");
  isRight = true;
  type("right");
  expect((await screen.findByText(/^Connected\. From now on/)).getAttribute("role")).toBe("status");
  expect(server.body("POST /me/google")).toEqual({ code: "c", verifier: "v", password: "right" });
  expect(screen.queryByLabelText("Password")).toBeNull();
  expect(screen.getByRole("button", { name: "Disconnect Google" })).toBeTruthy();
});

test.each([
  ["google_account_in_use", 409, /opens another account here, so nothing was changed/],
  ["google_sign_in_failed", 400, /may have taken too long/],
])("a code that is used up is thrown away: %s", async (error, status, words) => {
  open(false, true, { "POST /me/google": () => refuse(status, error) });
  act(() => setAdding(BACK));
  await screen.findByLabelText("Password");
  type("right");
  expect((await screen.findByRole("alert")).textContent).toMatch(words);
  expect(screen.queryByLabelText("Password")).toBeNull();
  expect(screen.getByRole("button", { name: "Continue with Google" })).toBeTruthy();
});

test("someone who stopped at Google is told here", async () => {
  open(false, true);
  act(() => setAdding({ purpose: "add", error: "You stopped at Google, so nothing was changed." }));
  expect((await screen.findByRole("alert")).textContent).toMatch(/^You stopped at Google/);
});

test("an account with a password can disconnect", async () => {
  const server = open(true, true);
  await screen.findByText(/^Connected\. Google opens this account/);
  press("Disconnect Google");
  expect(await screen.findByText(/^Disconnected\./)).toBeTruthy();
  expect(server.log()).toContain("DELETE /me/google karts");
  expect(screen.getByText(/^Not connected\./)).toBeTruthy();
});

test("an account without a password is told why it cannot disconnect", async () => {
  open(true, false);
  expect(await screen.findByText(/has no password, so Google is the only way in/)).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("an error can be tried again, and a lost sign-in is passed on", async () => {
  let reply = () => refuse(500, "internal_error");
  open(true, true, { "GET /me/google": () => reply() });
  await screen.findByRole("alert");
  expect(onLost).not.toHaveBeenCalled();
  reply = () => refuse(401, "not_signed_in");
  press("Try again");
  await vi.waitFor(() => expect(onLost).toHaveBeenCalledTimes(1));
});

test("nothing shows when the server has no Google sign-in, or for a guest", async () => {
  const server = open(true, true, { "GET /me/google": () => refuse(404, "not_found") });
  await vi.waitFor(() => expect(screen.queryByText("Sign in with Google")).toBeNull());
  server.remember({ token: "guest", username: null });
  const { container } = render(<GoogleSettings onLost={onLost} />);
  expect(container.textContent).toBe("");
});
