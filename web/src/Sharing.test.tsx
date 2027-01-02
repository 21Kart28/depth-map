import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "./App";
import { MAP, QUESTION, fakeServer, fillInBrowser, refuse } from "./fakeServer";
import { Sharing } from "./Sharing";

const CHOICES = [
  { id: "putting-off-task", label: "Putting off a task", answers: 4 },
  { id: "holding-back", label: "Not saying it", answers: 1 },
];
const SHARE = {
  id: "s1",
  therapist: "Dr. Ortiz",
  themes: ["putting-off-task"],
  answers: 3,
  created_at: "2026-12-01T09:00:00Z",
  accepted_at: "2026-12-01T10:00:00Z",
  expires_at: null,
};
const INVITE = { ...SHARE, id: "s2", therapist: null, accepted_at: null, expires_at: "2026-12-08T09:00:00Z" };
const VIEW = { therapist: "Dr. Ortiz", viewed_at: "2026-12-03T12:00:00Z", themes: ["putting-off-task"] };
const PREVIEW = {
  name: "Maya",
  made_up: true,
  themes: [{ id: "putting-off-task", label: "Putting off a task" }],
  map: MAP,
  changed_at: SHARE.created_at,
};

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const tick = (name: RegExp) => screen.getByRole<HTMLInputElement>("checkbox", { name });

// the patient's side of the API. shares and allowed are read at each request, so a test can
// change them
function sharingServer(answers = {}) {
  const server = fakeServer({
    "GET /me/sharing": () =>
      Response.json({
        allowed: server.allowed,
        choices: CHOICES,
        shares: server.shares,
        views: server.shares.length ? [VIEW] : [],
      }),
    "POST /me/shares": () => {
      server.shares = [...server.shares, INVITE];
      return Response.json({ ...INVITE, code: "k3Yw-code" }, { status: 201 });
    },
    "PUT /me/shares/s1": () => Response.json(SHARE),
    "DELETE /me/shares/s1": () => {
      server.shares = [];
      return new Response(null, { status: 204 });
    },
    "GET /me/shares/s1/preview": () => Response.json(PREVIEW),
    ...answers,
  }) as ReturnType<typeof fakeServer> & { shares: object[]; allowed: boolean };
  server.shares = [SHARE];
  server.allowed = true;
  return server;
}

async function show(server = sharingServer()) {
  render(<Sharing token="m" on onLost={vi.fn()} />);
  await screen.findByText("Dr. Ortiz");
  return server;
}

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

test("it says which answers are shared and which never are", async () => {
  await show();
  expect(screen.getByText(/only if every theme on it is ticked/)).toBeTruthy();
  expect(screen.getByText(/flagged for danger is never shared/)).toBeTruthy();
  expect(tick(/^Putting off a task 4 answers$/).checked).toBe(false);
  expect(tick(/^Not saying it 1 answer$/)).toBeTruthy();
});

test("an invite is made for the ticked themes, and its code shows once", async () => {
  const server = await show();
  expect(button("Make an invite")).toHaveProperty("disabled", true);
  fireEvent.click(tick(/^Not saying it/));
  fireEvent.click(button("Make an invite"));

  expect(await screen.findByText("k3Yw-code")).toBeTruthy();
  expect(screen.getByText(/It is shown only now, and it works until Dec 8/)).toBeTruthy();
  expect(server.body("POST /me/shares")).toEqual({ themes: ["holding-back"] });
  expect(server.log()).toContain("POST /me/shares m");
  expect(await screen.findByText("Code not used yet")).toBeTruthy();
  expect(tick(/^Not saying it/).checked).toBe(false);
});

test("what is shared already and who looked come before the new invite", async () => {
  await show();
  const after = Node.DOCUMENT_POSITION_FOLLOWING;
  const form = screen.getByRole("group", { name: "Themes for a new invite" });
  expect(screen.getByRole("heading", { name: "Your invites" }).compareDocumentPosition(form)).toBe(after);
  expect(screen.getByText("Who looked (1)").compareDocumentPosition(form)).toBe(after);
});

test("with sharing turned off, access can still be taken back, and no new invite made", async () => {
  const server = sharingServer();
  server.allowed = false;
  render(<Sharing token="m" on={false} onLost={vi.fn()} />);
  expect(await screen.findByText("Dr. Ortiz")).toBeTruthy();
  expect(screen.getByText(/^Sharing is turned off here for now/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Make an invite" })).toBeNull();
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(button("See what they see")).toBeTruthy();
  expect(button("Change")).toBeTruthy();
  expect(screen.getByText(/^Dr. Ortiz, Dec 3/)).toBeTruthy();

  fireEvent.click(button("Take back access"));
  fireEvent.click(within(screen.getByRole("group", { name: "Are you sure?" })).getByRole("button", { name: "Take back access" }));
  await waitFor(() => expect(screen.queryByRole("region", { name: "Sharing" })).toBeNull());
  expect(server.log()).toContain("DELETE /me/shares/s1 m");
});

test("each invite says who has it and how many answers it shows", async () => {
  await show();
  const share = within(screen.getByText("Dr. Ortiz").closest("li")!);
  expect(share.getByText("Putting off a task. That shows 3 answers now.")).toBeTruthy();
});

test("the themes of an invite can be changed", async () => {
  const server = await show();
  fireEvent.click(button("Change"));
  const boxes = within(screen.getByRole("group", { name: "Themes in this invite" }));
  expect(boxes.getByRole<HTMLInputElement>("checkbox", { name: /^Putting off a task/ }).checked).toBe(true);
  fireEvent.click(boxes.getByRole("checkbox", { name: /^Not saying it/ }));
  fireEvent.click(button("Save"));

  await waitFor(() => expect(screen.queryByRole("button", { name: "Save" })).toBeNull());
  expect(server.body("PUT /me/shares/s1")).toEqual({ themes: ["putting-off-task", "holding-back"] });
  expect(server.log().at(-1)).toBe("GET /me/sharing m");
});

test("taking access back asks first, and then the invite is gone", async () => {
  const server = await show();
  fireEvent.click(button("Take back access"));
  const sure = within(screen.getByRole("group", { name: "Are you sure?" }));
  expect(sure.getByText(/^Dr. Ortiz will see nothing of yours from then on/)).toBeTruthy();
  expect(document.activeElement).toBe(sure.getByRole("button", { name: "Keep sharing" }));
  fireEvent.click(sure.getByRole("button", { name: "Keep sharing" }));
  expect(server.log().filter((line) => line.startsWith("DELETE"))).toEqual([]);

  fireEvent.click(button("Take back access"));
  fireEvent.click(within(screen.getByRole("group", { name: "Are you sure?" })).getByRole("button", { name: "Take back access" }));
  await waitFor(() => expect(screen.queryByText("Dr. Ortiz")).toBeNull());
  expect(server.log()).toContain("DELETE /me/shares/s1 m");
  expect(screen.queryByRole("heading", { name: "Your invites" })).toBeNull();
});

test("the preview is the read-only Map, and a change closes it", async () => {
  const server = await show();
  fireEvent.click(button("See what they see"));
  expect(await screen.findByRole("heading", { name: "What Dr. Ortiz sees" })).toBeTruthy();
  fireEvent.click(button(/^Putting off a task, 1 answer/));
  const panel = within(screen.getByRole("complementary", { name: "Details" }));
  expect(panel.getAllByRole("button").map((control) => control.textContent)).toEqual(["Close"]);
  expect(server.log()).toContain("GET /me/shares/s1/preview m");

  fireEvent.click(button("Change"));
  fireEvent.click(button("Save"));
  await waitFor(() => expect(screen.queryByRole("heading", { name: "What Dr. Ortiz sees" })).toBeNull());
});

test("the log lists who looked, when and at which themes", async () => {
  await show();
  expect(screen.getByText("Who looked (1)")).toBeTruthy();
  expect(screen.getByText(/^Dr. Ortiz, Dec 3, \d+:00 [AP]M: Putting off a task$/)).toBeTruthy();
});

test("a failed change says why and changes nothing on the page", async () => {
  await show(sharingServer({ "DELETE /me/shares/s1": () => refuse(404, "not_found") }));
  fireEvent.click(button("Take back access"));
  fireEvent.click(within(screen.getByRole("group", { name: "Are you sure?" })).getByRole("button", { name: "Take back access" }));
  expect(await screen.findByText("That invite is gone.")).toBeTruthy();
  expect(screen.getByText("Dr. Ortiz")).toBeTruthy();
});

test("with sharing off, an account that shared before still sees it and can take it back", async () => {
  const server = sharingServer();
  server.allowed = false;
  server.remember({ token: "a", username: "kart" });
  render(<App />);
  expect(await screen.findByText("Dr. Ortiz")).toBeTruthy();
  expect(button("Take back access")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Make an invite" })).toBeNull();
});

const SHARING_ON = { "GET /health": () => Response.json({ provider: "fake", sharing: true }) };

test("with sharing off, an account has no sharing on the page and a new one cannot be a therapist's", async () => {
  const server = sharingServer();
  server.allowed = false;
  server.shares = [];
  server.remember({ token: "a", username: "kart" });
  const { unmount } = render(<App />);
  await screen.findByText(/^1 answer stored/);
  await waitFor(() => expect(server.log()).toContain("GET /me/sharing a"));
  fireEvent.click(button("Signed in as kart"));
  expect(screen.queryByRole("button", { name: "Sharing" })).toBeNull();
  expect(screen.queryByRole("region", { name: "Sharing" })).toBeNull();
  unmount();

  localStorage.clear();
  render(<App />);
  await screen.findByText(/^Nothing is stored about you/);
  fireEvent.click(button("Sign in"));
  fireEvent.click(button("Make an account"));
  expect(screen.getByLabelText("Password")).toBeTruthy();
  expect(screen.queryByRole("checkbox")).toBeNull();
});

test("with sharing on, an account picks what to share, and a guest does not", async () => {
  const server = sharingServer(SHARING_ON);
  server.remember({ token: "a", username: "kart" });
  const { unmount } = render(<App />);
  expect(await screen.findByRole("heading", { name: "Sharing with a therapist" })).toBeTruthy();
  expect(await screen.findByText("Dr. Ortiz")).toBeTruthy();
  expect(server.log()).toContain("GET /me/sharing a");
  fireEvent.click(button("Signed in as kart"));
  fireEvent.click(button("Sharing"));
  expect(document.activeElement).toBe(screen.getByRole("heading", { name: "Sharing with a therapist" }));
  unmount();

  server.remember({ token: "g", username: null });
  render(<App />);
  await screen.findByText(/^1 answer stored/);
  expect(screen.queryByRole("heading", { name: "Sharing with a therapist" })).toBeNull();
});

test("with sharing on, a new account can be a therapist's, and sees people in place of the journal", async () => {
  const server = sharingServer({ ...SHARING_ON, "GET /therapist/patients": () => Response.json([]) });
  render(<App />);
  expect(await screen.findByLabelText(QUESTION.text)).toBeTruthy();
  await screen.findByText(/^Nothing is stored about you/);
  fireEvent.click(button("Sign in"));
  fireEvent.click(button("Make an account"));
  fireEvent.change(screen.getByLabelText("Name"), { target: { value: "doc" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct horse battery" } });
  fireEvent.click(screen.getByRole("checkbox", { name: /^This account is for a therapist/ }));
  fireEvent.submit(screen.getByLabelText("Name").closest("form")!);

  expect(await screen.findByRole("heading", { name: "People who share with you" })).toBeTruthy();
  expect(server.body("POST /accounts")).toMatchObject({ username: "doc", therapist: true });
  expect(screen.queryByLabelText(QUESTION.text)).toBeNull();
  expect(screen.queryByRole("region", { name: "Map" })).toBeNull();
  expect(screen.queryByRole("heading", { name: "Sharing with a therapist" })).toBeNull();
  expect(server.log()).toContain("GET /therapist/patients token-1");
});
