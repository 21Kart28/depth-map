import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { fakeServer, refuse } from "../fakeServer";
import { saveSession } from "../session";
import { keepGuest, myGuests, useGuestAnswers } from "./guests";
import { MoveAnswers } from "./MoveAnswers";

const onDone = vi.fn();
const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

function Page() {
  const count = useGuestAnswers();
  return count > 0 ? <MoveAnswers count={count} onDone={onDone} /> : <p>Nothing to ask</p>;
}

// kart signed in, and the guest who was here before wrote this many answers
function open(answers: Parameters<typeof fakeServer>[0] = {}, count = 2) {
  const server = fakeServer(answers);
  server.remember({ token: "karts", username: "kart" });
  server.people.set("guest", { username: null, answers: count });
  keepGuest("guest", "kart", count);
  render(<Page />);
  return server;
}

beforeEach(() => onDone.mockClear());

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("moves the answers and then forgets the guest's key", async () => {
  const server = open();
  expect(screen.getByRole("heading").textContent).toBe("You wrote 2 answers here before you signed in");
  press("Move my answers");
  // the key stays until the server has said yes
  expect(myGuests()).toHaveLength(1);
  expect(await screen.findByText("Nothing to ask")).toBeTruthy();
  expect(onDone).toHaveBeenCalledTimes(1);
  expect(server.log()).toEqual(["POST /me/guest karts"]);
  expect(server.body("POST /me/guest")).toEqual({ guest_token: "guest" });
  expect(localStorage.getItem("depthmap-left-behind")).toBeNull();
});

test("one answer is called one", () => {
  open({}, 1);
  expect(screen.getByRole("heading").textContent).toBe("You wrote 1 answer here before you signed in");
  expect(screen.getByRole("button", { name: "Move my answer" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Delete it" })).toBeTruthy();
});

test("deletes only after a second yes, and with the guest's key", async () => {
  const server = open();
  press("Delete them");
  const keep = screen.getByRole("button", { name: "Keep them" });
  expect(document.activeElement).toBe(keep);
  fireEvent.click(keep);
  expect(server.log()).toEqual([]);
  press("Delete them");
  press("Delete for good");
  expect(await screen.findByText("Nothing to ask")).toBeTruthy();
  expect(server.log()).toEqual(["DELETE /me guest"]);
  // the account is still there
  expect(server.people.has("karts")).toBe(true);
  expect(onDone).toHaveBeenCalledTimes(1);
});

test("an error loses nothing, and it can be tried again", async () => {
  let isDown = true;
  const server = open({
    "POST /me/guest": () => (isDown ? refuse(500, "internal_error") : new Response(null, { status: 204 })),
  });
  press("Move my answers");
  expect((await screen.findByRole("alert")).textContent).toMatch(/went wrong on the server/);
  expect(myGuests()).toHaveLength(1);
  expect(onDone).not.toHaveBeenCalled();
  isDown = false;
  press("Move my answers");
  await waitFor(() => expect(onDone).toHaveBeenCalledTimes(1));
  expect(server.log().filter((line) => line.startsWith("POST"))).toHaveLength(2);
});

test("a server without the route does not count as done", async () => {
  open({ "POST /me/guest": () => refuse(404, "not_found") });
  press("Move my answers");
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(myGuests()).toHaveLength(1);
});

test("answers that another tab has moved already are done", async () => {
  const server = open({ "POST /me/guest": () => refuse(404, "not_found") });
  server.people.delete("guest");
  press("Move my answers");
  expect(await screen.findByText("Nothing to ask")).toBeTruthy();
  expect(onDone).toHaveBeenCalledTimes(1);
});

test("deciding later keeps the key and asks again after the next sign-in", async () => {
  const server = open();
  press("Decide later");
  expect(screen.getByText("Nothing to ask")).toBeTruthy();
  expect(myGuests()).toHaveLength(1);
  expect(server.log()).toEqual([]);
  act(() => keepGuest("another", "kart", 1));
  expect(screen.getByRole("heading").textContent).toMatch(/^You wrote 3 answers/);
  press("Move my answers");
  await screen.findByText("Nothing to ask");
  expect(server.log()).toEqual(["POST /me/guest karts", "POST /me/guest karts"]);
});

test("someone else on this computer is not asked about them", () => {
  open();
  act(() => {
    saveSession({ token: "mayas", username: "maya" });
    keepGuest("hers", "kart", 1);
  });
  expect(screen.getByText("Nothing to ask")).toBeTruthy();
});

test("it says that a therapist can get moved answers too", () => {
  open();
  expect(screen.getByText(/A therapist sees none of it until you share an answer/)).toBeTruthy();
});

test("in a therapist's account they can only be deleted or kept for later", () => {
  open();
  cleanup();
  render(<MoveAnswers count={2} canMove={false} onDone={onDone} />);
  expect(screen.getByText(/A therapist's account holds no answers, so they cannot move there/)).toBeTruthy();
  expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual(["Delete them", "Decide later"]);
});
