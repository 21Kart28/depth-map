import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { App } from "../App";
import { FLAGGED, fakeServer, fillInBrowser, reads, refuse } from "../fakeServer";
import { savedSession } from "../session";
import { ONE, fakeClient } from "./fakeClient";

const TEXT = "I put the task off again.";

beforeEach(fillInBrowser);

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
});

const press = (name: string) => fireEvent.click(screen.getByRole("button", { name }));
const title = () => screen.getByRole("heading", { level: 1 }).textContent;

function open(hash = "#today") {
  history.replaceState(null, "", `/${hash}`);
  return render(<App />);
}

async function answer(question: string) {
  fireEvent.change(await screen.findByLabelText(question), { target: { value: TEXT } });
  press("Save");
  return within(await screen.findByRole("region", { name: "Your answer" }));
}

test("a client has three screens, and the therapist's name over the question", async () => {
  const { mine, share } = fakeClient();
  open();
  expect(await screen.findByLabelText(mine.question!.text)).toBeTruthy();
  const places = within(screen.getByRole("navigation")).getAllByRole("link");
  expect(places.map((link) => link.textContent!.split(" ")[0])).toEqual(["Today", "Answers", "Sharing", "Settings"]);
  expect(screen.getByText(/^Next session with Dr. Ortiz/)).toBeTruthy();
  expect(screen.getByText(/^Dr. Ortiz is not told when you write/).textContent).toBe(
    "Dr. Ortiz is not told when you write. In danger, call 911, or call or text 988.",
  );
  expect(screen.getByText(share.agreed!)).toBeTruthy();
});

test("a new answer stays with the client until they share it", async () => {
  const { mine, log, body } = fakeClient();
  open();
  const saved = await answer(mine.question!.text);
  expect(saved.getByText("A keyword program sorted this answer. It can be wrong.")).toBeTruthy();
  expect(saved.getByText("Putting things off")).toBeTruthy();
  // nothing was worded, so there is no heading for it
  expect(saved.queryByText(/^Worded by AI/)).toBeNull();
  // no reflection and no question back, whatever the model wrote
  expect(screen.queryByText(/landlord/)).toBeNull();
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([]);

  fireEvent.click(saved.getByRole("button", { name: "Let Dr. Ortiz see it" }));
  expect(await saved.findByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  expect(body(`PUT ${ONE}/answers`)).toEqual({ entry_id: "new", released: true });

  fireEvent.click(saved.getByRole("button", { name: "Take it back" }));
  expect(
    await saved.findByText("Dr. Ortiz does not see this answer any more. They may have read it before."),
  ).toBeTruthy();
  expect(body(`PUT ${ONE}/answers`)).toEqual({ entry_id: "new", released: false });
});

test("keeping an answer sends nothing, and the next question comes", async () => {
  const { mine, log } = fakeClient();
  open();
  const saved = await answer(mine.question!.text);
  press("Keep it to myself");
  expect(saved.getByText("Dr. Ortiz does not see this answer.")).toBeTruthy();
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([]);
  await waitFor(() => expect(screen.getByRole("button", { name: "Next question" }).matches(":disabled")).toBe(false));
  press("Next question");
  expect(await screen.findByLabelText(mine.question!.text)).toHaveProperty("value", "");
});

test("the client reads their own words again while they decide", async () => {
  const { mine } = fakeClient();
  open();
  const { text } = mine.question!;
  const saved = await answer(text);
  expect(saved.getByText(text)).toBeTruthy();
  expect(saved.getByText(TEXT).tagName).toBe("BLOCKQUOTE");
  // the way on is a light button until they have said who sees it
  const next = () => screen.getByRole("button", { name: "Next question" }).className;
  expect(next()).toBe("quiet");
  press("Keep it to myself");
  expect(next()).toBe("outlined");
});

test("an answer with a theme that is not shared says so, and sharing it shares the theme first", async () => {
  const { mine, share, log, body } = fakeClient({}, ["putting-off-task", "avoiding-person"]);
  const before = share.themes;
  open();
  const saved = await answer(mine.question!.text);
  const why =
    "You do not share Steering clear of someone yet. If you share this answer, you share that theme too. Other answers stay as they are.";
  expect(saved.getByText(reads(why))).toBeTruthy();
  expect(saved.getByRole("button", { name: "Keep it to myself" })).toBeTruthy();
  const shown = share.shown;
  fireEvent.click(saved.getByRole("button", { name: "Let Dr. Ortiz see it" }));
  expect(await saved.findByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([`PUT ${ONE} t`, `PUT ${ONE}/answers t`]);
  expect(body(`PUT ${ONE}`)).toEqual({ themes: [...before, "avoiding-person"] });
  expect([...share.shown].sort()).toEqual([...shown, "new"].sort());
});

test("an answer that was shared before and comes back with the theme is counted", async () => {
  const { mine, share } = fakeClient({}, ["putting-off-task", "avoiding-person"]);
  // its two themes are not shared, and one of them is the new answer's too
  share.released.push("m11");
  share.themes.push("anticipating-rejection");
  open();
  const saved = await answer(mine.question!.text);
  const why =
    "You do not share Steering clear of someone yet. If you share this answer, you share that theme too. 1 answer you shared before can be read again too.";
  expect(saved.getByText(reads(why))).toBeTruthy();
});

test("the first answer is shared after the page has said what that means", async () => {
  const { mine, log, body } = fakeClient({}, ["putting-off-task"], "Ines");
  open();
  const saved = await answer(mine.question!.text);
  press("Let Dr. Ortiz see it");
  expect(saved.getByRole("heading", { name: "What Dr. Ortiz will see" })).toBeTruthy();
  press("Not now");
  press("Let Dr. Ortiz see it");
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([]);
  press("Share this answer");
  expect(await saved.findByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  expect(saved.queryByRole("heading", { name: "What Dr. Ortiz will see" })).toBeNull();
  expect(body("PUT /me/shares/share-ines")).toEqual({ themes: ["putting-off-task"] });
  expect(body("PUT /me/shares/share-ines/answers")).toEqual({ entry_id: "new", released: true });
});

test("an answer without a theme can get one from the client, and is shared with it", async () => {
  const { mine, log, body } = fakeClient({}, []);
  open();
  const saved = await answer(mine.question!.text);
  expect(saved.getByText("No theme fits this answer. Pick one to share it with Dr. Ortiz, or keep it to yourself.")).toBeTruthy();
  expect(saved.queryByRole("button", { name: /^Let/ })).toBeNull();
  expect(saved.getByRole("button", { name: "Keep it to myself" })).toBeTruthy();

  const field = saved.getByLabelText("Theme");
  const others = within(field).getByRole("group", { name: "Other themes" });
  expect(within(others).getByRole("option", { name: "Steering clear of someone" })).toBeTruthy();
  expect(within(others).queryByRole("option", { name: "Friendships" })).toBeNull();
  fireEvent.change(field, { target: { value: "friendships" } });
  // picking alone sends nothing
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([]);
  fireEvent.click(saved.getByRole("button", { name: "Let Dr. Ortiz see it" }));
  expect(await saved.findByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  expect(body("PUT /entries/new/themes")).toEqual({ themes: ["friendships"] });
  expect(body(`PUT ${ONE}/answers`)).toEqual({ entry_id: "new", released: true });
  expect(saved.getByText("You picked Friendships. Dr. Ortiz reads that you did.")).toBeTruthy();
});

test("a picked theme that is not shared is shared with the answer, and the page says so before", async () => {
  const { mine, share, log } = fakeClient({}, []);
  open();
  const saved = await answer(mine.question!.text);
  fireEvent.change(saved.getByLabelText("Theme"), { target: { value: "avoiding-person" } });
  expect(saved.getByText("Steering clear of someone", { selector: "strong" })).toBeTruthy();
  fireEvent.click(saved.getByRole("button", { name: "Let Dr. Ortiz see it" }));
  expect(await saved.findByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  const sent = ["/entries/new/themes", ONE, `${ONE}/answers`];
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual(sent.map((path) => `PUT ${path} t`));
  expect(share.themes).toContain("avoiding-person");
});

test("a theme that does not fit comes off, and Undo puts it back with the sharing it had", async () => {
  const { body, share } = fakeClient();
  open("#answers/m16");
  const article = within(await screen.findByRole("article", { name: "Open answer" }));
  await article.findByText("Dr. Ortiz can read this answer.");
  const off = (name: string) => article.getByRole("button", { name: `Does not fit: ${name}` });

  fireEvent.click(off("Holding something back"));
  const undo = await article.findByRole("button", { name: "Undo: Holding something back" });
  expect(body("PUT /entries/m16/themes")).toEqual({ themes: ["work-or-school"] });
  // it still has a theme that is shared
  expect(article.getByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  // what was worded with the themes goes with them
  expect(article.getByText("You changed the themes of this answer. The AI wording is left out.")).toBeTruthy();
  expect(article.queryByRole("region", { name: "Worded by AI" })).toBeNull();

  fireEvent.click(off("Work or school"));
  const none = "This answer has no theme now, so Dr. Ortiz does not see it. To share it, pick a theme.";
  expect(await article.findByText(none)).toBeTruthy();
  expect(share.shown).not.toContain("m16");

  fireEvent.click(article.getByRole("button", { name: "Undo: Work or school" }));
  expect(await article.findByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  fireEvent.click(undo);
  await article.findByRole("button", { name: "Does not fit: Holding something back" });
  // the same as before anything was taken off, so it counts as not changed
  expect(body("PUT /entries/m16/themes")).toEqual({ themes: null });
  expect(article.getByText("AI sorted this answer. It can be wrong.")).toBeTruthy();
  expect(share.shown).toContain("m16");
});

test("taking off the theme that held an answer back shares nothing by itself", async () => {
  const { share } = fakeClient();
  // shared once, and then the client stopped sharing one of its themes
  share.released.push("m11");
  open("#answers/m11");
  const article = within(await screen.findByRole("article", { name: "Open answer" }));
  for (const name of ["Steering clear of someone", "Expecting to be turned down"]) {
    fireEvent.click(await article.findByRole("button", { name: `Does not fit: ${name}` }));
    await article.findByRole("button", { name: `Undo: ${name}` });
  }
  const rest = screen.queryByText(/^This answer has no theme now/);
  if (!rest) expect(article.getByRole("button", { name: "Let Dr. Ortiz see it" })).toBeTruthy();
  expect(share.shown).not.toContain("m11");
});

test("what AI words for the therapist is shown to the client first", async () => {
  const { mine } = fakeClient();
  open("#answers/m16");
  const article = within(await screen.findByRole("article", { name: "Open answer" }));
  const block = within(await article.findByRole("region", { name: "Worded by AI" }));
  await waitFor(() => expect(block.getByRole("heading").textContent).toBe("Worded by AI, Dr. Ortiz sees this too"));
  const { wish } = mine.entries.find(({ id }) => id === "m16")!.analysis!.relational_episode!;
  expect(block.getByText(wish)).toBeTruthy();
  fireEvent.click(article.getByRole("button", { name: "Take it back" }));
  await article.findByText(/^Dr. Ortiz does not see this answer any more/);
  expect(block.getByRole("heading").textContent).toMatch(/gets this too if you share the answer$/);
});

test("a flagged answer gets the fixed reply, and says that the therapist is not told", async () => {
  const { mine } = fakeClient({ "POST /entries": () => Response.json(FLAGGED, { status: 201 }) });
  open();
  const saved = await answer(mine.question!.text);
  expect(saved.getByText(FLAGGED.paragraphs[0])).toBeTruthy();
  expect(saved.getByText(/^Dr. Ortiz does not get this answer and is not told about it/)).toBeTruthy();
  expect(saved.queryByRole("button", { name: /^Let/ })).toBeNull();
  // nothing beside it asks for more words
  expect(screen.queryByRole("heading", { name: /^For your session/ })).toBeNull();
});

test("an answer that could not be saved stays in the box, with the crisis lines if it was flagged", async () => {
  const lines = { emergency: FLAGGED.emergency, resources_intro: FLAGGED.resources_intro, resources: FLAGGED.resources };
  const { mine } = fakeClient({ "POST /entries": () => refuse(503, "service_unavailable", lines) });
  open();
  fireEvent.change(await screen.findByLabelText(mine.question!.text), { target: { value: TEXT } });
  press("Save");
  expect((await screen.findByRole("alert")).textContent).toContain("988 Lifeline");
  expect(screen.getByLabelText(mine.question!.text)).toHaveProperty("value", TEXT);
});

async function writeLine(text: string) {
  fireEvent.click(await screen.findByRole("button", { name: "Change it" }));
  fireEvent.change(screen.getByLabelText("What I want to talk about"), { target: { value: text } });
  press("Send to Dr. Ortiz");
}

test("a line for the session is sent, and can be taken back", async () => {
  const { body } = fakeClient();
  open();
  await writeLine("  The weekend job. ");
  expect(await screen.findByText("Sent.")).toBeTruthy();
  expect(body(`PUT ${ONE}/agenda`)).toEqual({ text: "The weekend job." });
  expect(screen.getByText("The weekend job.")).toBeTruthy();

  press("Take it back");
  expect(await screen.findByText("Dr. Ortiz no longer has a line from you.")).toBeTruthy();
  expect(body(`PUT ${ONE}/agenda`)).toEqual({ text: null });
  expect(screen.getByRole("button", { name: "Add a line" })).toBe(document.activeElement);
});

test("a line that is flagged shows the fixed reply, and no earlier line", async () => {
  const unsent_agenda_at = new Date().toISOString();
  const flagged = { sent: false, reason: "flagged", agenda: null, agenda_at: null, unsent_agenda_at, safe_response: FLAGGED };
  const { share, mine } = fakeClient({ [`PUT ${ONE}/agenda`]: () => Response.json(flagged) });
  const before = share.agenda!;
  open();
  await writeLine("something");
  const note = await screen.findByText(/^Dr. Ortiz did not get this line\. Your earlier line is off their page too\./);
  expect(screen.getByText(FLAGGED.paragraphs[0])).toBeTruthy();
  // directly under the numbers, before the fixed words
  expect(note.parentElement!.firstElementChild).toBe(note);
  expect(note.parentElement!.previousElementSibling!.className).toBe("calls");
  expect(screen.queryByText(before)).toBeNull();
  // nothing asks for more words
  expect(screen.queryByRole("textbox")).toBeNull();

  press("Back to the question");
  expect(screen.getByLabelText(mine.question!.text)).toBeTruthy();
  expect(screen.getByText(/^Your line of .* was not sent to Dr. Ortiz\. If you want them to know/)).toBeTruthy();
});

test("before the first line the page says what the therapist will see, once", async () => {
  const { log } = fakeClient({}, [], "Ines");
  open();
  fireEvent.click(await screen.findByRole("button", { name: "Add a line" }));
  expect(screen.getByRole("heading", { name: "What Dr. Ortiz will see" })).toBeTruthy();
  press("Not now");
  press("Add a line");
  press("Write the line");
  expect(screen.getByText(/^If the check marks it as a sign of danger, Dr\. Ortiz does not get it and nobody is told/)).toBeTruthy();
  press("Cancel");
  press("Add a line");
  expect(screen.getByLabelText("What I want to talk about")).toBeTruthy();
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([]);
});

test("themes that are shared again say which answers come back with them", async () => {
  const { share, mine } = fakeClient();
  share.themes = share.themes.filter((theme) => theme !== "friendships");
  share.shown = share.shown.filter((id) => !mine.entries.find((entry) => entry.id === id)!.analysis!.themes.includes("friendships"));
  open("#sharing");
  fireEvent.click(await screen.findByRole("button", { name: "Change the themes" }));
  expect(screen.queryByText(/that you shared before/)).toBeNull();
  fireEvent.click(screen.getByRole("checkbox", { name: /^Friendships/ }));
  expect(screen.getByText(/^With these themes Dr\. Ortiz can read \d answers? again that you shared before\.$/)).toBeTruthy();
});

test("a line that could not be checked stays in the box", async () => {
  const not = { sent: false, reason: "not_checked", agenda: null, agenda_at: null, unsent_agenda_at: null, safe_response: null };
  fakeClient({ [`PUT ${ONE}/agenda`]: () => Response.json(not) });
  open();
  await writeLine("The weekend job.");
  expect(await screen.findByText(/^This line was not sent/)).toBeTruthy();
  expect(screen.getByLabelText("What I want to talk about")).toHaveProperty("value", "The weekend job.");
});

test("the list marks only what is not shared, and the client changes that under the answer", async () => {
  const { mine, share, body } = fakeClient();
  open("#answers");
  await screen.findByText(new RegExp(`^${mine.entries.length} answers\\. Dr\\. Ortiz can read ${share.shown.length}\\.$`));
  const rows = within(screen.getByRole("list", { name: "Your answers" })).getAllByRole("link");
  expect(rows).toHaveLength(mine.entries.length);
  expect(rows.filter((row) => /not shared$/.test(row.textContent!))).toHaveLength(mine.entries.length - share.shown.length);

  fireEvent.click(rows[mine.entries.findIndex(({ id }) => id === "m24")]);
  const article = within(screen.getByRole("article", { name: "Open answer" }));
  await waitFor(() => expect(article.getByText("Dr. Ortiz does not see this answer.")).toBeTruthy());
  fireEvent.click(article.getByRole("button", { name: "Let Dr. Ortiz see it" }));
  expect(await article.findByText("Dr. Ortiz can read this answer.")).toBeTruthy();
  expect(body(`PUT ${ONE}/answers`)).toEqual({ entry_id: "m24", released: true });
  fireEvent.click(article.getByRole("button", { name: "Take it back" }));
  expect(await article.findByText(/^Dr. Ortiz does not see this answer any more/)).toBeTruthy();
});

test("an answer held back by its themes says which ones are shared with it", async () => {
  fakeClient();
  open("#answers/m11");
  const article = within(await screen.findByRole("article", { name: "Open answer" }));
  const why =
    "You do not share Steering clear of someone and Expecting to be turned down yet. If you share this answer, you share those themes too. Other answers stay as they are.";
  expect(article.getByText(reads(why))).toBeTruthy();
  expect(article.getByText("Dr. Ortiz does not see this answer.")).toBeTruthy();
  expect(article.getByRole("button", { name: "Let Dr. Ortiz see it" })).toBeTruthy();
});

test("the first themes are shared only after the page has said what that means", async () => {
  const { log, body } = fakeClient({}, [], "Ines");
  open("#sharing");
  fireEvent.click(await screen.findByRole("button", { name: "Choose themes" }));
  const ticks = screen.getAllByRole<HTMLInputElement>("checkbox");
  // nothing is ticked for them
  expect(ticks.filter((tick) => tick.checked)).toEqual([]);
  fireEvent.click(screen.getByRole("checkbox", { name: /^Friendships/ }));
  press("Go on");
  expect(screen.getByText(/a court or insurer may be able to ask for it/)).toBeTruthy();
  expect(screen.getByText(/may never see it, and nobody is alerted/)).toBeTruthy();
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([]);

  press("Not now");
  expect(log().filter((line) => line.startsWith("PUT"))).toEqual([]);
  press("Choose themes");
  fireEvent.click(screen.getByRole("checkbox", { name: /^Friendships/ }));
  press("Go on");
  press("Share these themes");
  await screen.findByRole("button", { name: "Change the themes" });
  expect(body("PUT /me/shares/share-ines")).toEqual({ themes: ["friendships"] });
});

test("the client can look at the page as the therapist gets it", async () => {
  const { log } = fakeClient();
  open("#sharing/page");
  expect(await screen.findByText("Before your session with Maya")).toBeTruthy();
  expect(log()).toContain(`GET ${ONE}/preview t`);
  // only to look at
  expect(screen.queryByRole("button", { name: /^(Edit|Print|Copy)/ })).toBeNull();
});

test("someone who stops sharing keeps their answers, and can still delete them", async () => {
  const { people, log } = fakeClient();
  const view = open("#sharing");
  await screen.findByRole("heading", { name: "Who looked" });
  fireEvent.click(screen.getByRole("button", { name: "Stop sharing" }));
  expect(screen.getByText(/What was read or copied before stays with them/)).toBeTruthy();
  fireEvent.click(screen.getAllByRole("button", { name: "Stop sharing" }).at(-1)!);
  expect(await screen.findByText(/^You share with nobody now/)).toBeTruthy();
  expect(log()).toContain(`DELETE ${ONE} t`);

  // the same screens at the next visit, and not a journal with an AI that writes back
  Object.assign(people.get("t")!, { has_therapist: false, was_client: true });
  view.unmount();
  open("#answers");
  expect(await screen.findByText(/^24 answers\. No therapist sees them\.$/)).toBeTruthy();
  await waitFor(() => expect(savedSession()!.side).toBe("client"));
  expect(screen.getByText("No therapist sees this answer.")).toBeTruthy();
  press("Delete this answer");
  press("Delete for good");
  await waitFor(() => expect(log()).toContain("DELETE /entries/m16 t"));

  fireEvent.click(screen.getByRole("link", { name: "Today" }));
  expect(await screen.findByText(/^No therapist is connected to this account/)).toBeTruthy();
});

test("a client reads that their therapist stopped getting their answers", async () => {
  const { mine, share, people } = fakeClient();
  mine.sharing.shares = [];
  mine.sharing.ended = [{ therapist: share.therapist, ended_at: "2027-01-02T18:00:00Z" }];
  Object.assign(people.get("t")!, { has_therapist: false, was_client: true });
  open("#sharing");
  const words =
    "On Jan 2, Dr. Ortiz stopped getting your answers. This is only about this site, not about your sessions. If you wonder why, ask. Your answers stay with you.";
  expect(await screen.findByText(words)).toBeTruthy();
  fireEvent.click(screen.getByRole("link", { name: "Today" }));
  expect(await screen.findByLabelText("Code from your therapist")).toBeTruthy();
  expect(screen.getByText(words)).toBeTruthy();
});

test("a sign-in that ends while the client writes is asked for again, and the words stay", async () => {
  const { mine, people } = fakeClient({ "POST /entries": () => refuse(401, "not_signed_in") });
  open();
  fireEvent.change(await screen.findByLabelText(mine.question!.text), { target: { value: TEXT } });
  people.delete("t");
  press("Save");
  expect(await screen.findByText("Your sign-in has ended")).toBeTruthy();
  expect(screen.getByLabelText(mine.question!.text)).toHaveProperty("value", TEXT);
});

test("a server that does not answer can be asked again", async () => {
  fakeClient({ "GET /me/sharing": () => new Response("", { status: 500 }) });
  open();
  expect((await screen.findByRole("alert")).textContent).toMatch(/went wrong on the server/);
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("the settings say what a client has here, and what deleting takes along", async () => {
  const { people } = fakeClient();
  open();
  await screen.findByRole("textbox");
  await screen.findByRole("link", { name: "Answers 24" });
  // one more since the page was opened
  people.get("t")!.answers++;
  fireEvent.click(screen.getByRole("link", { name: "Settings" }));
  expect(await screen.findByText(/^25 answers stored, with their themes, your line/)).toBeTruthy();
  // a model that writes back is only for a journal
  expect(screen.queryByLabelText("Invite code")).toBeNull();
  press("Delete my answers");
  expect(screen.getByText(/the connection to your therapist/)).toBeTruthy();
  expect(title()).toBe("Settings");
});

test("the name a therapist sees is changed in the settings, and is not the one for signing in", async () => {
  const { people, body } = fakeClient({
    "PUT /me/name": () => {
      Object.assign(people.get("t")!, { name: "Maya L." });
      return Response.json({});
    },
  });
  open("#settings");
  expect((await screen.findByText(/^The name your therapist sees: Maya/)).textContent).toBe("The name your therapist sees: Maya Change it");
  press("Change it");
  fireEvent.change(screen.getByLabelText("Name your therapist sees"), { target: { value: " Maya L. " } });
  press("Save the name");
  expect(await screen.findByText(/^The name your therapist sees: Maya L\./)).toBeTruthy();
  expect(body("PUT /me/name")).toEqual({ name: "Maya L." });
  expect(screen.getByText("Signed in as Maya.")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Change it" })).toBe(document.activeElement);
});

test("a new account without a therapist gets the code box and no journal", async () => {
  const server = fakeServer();
  server.remember({ token: "t", username: "sam", side: "none" }, true, { answers: 0 });
  open();
  expect(await screen.findByText(/^No therapist is connected to this account/)).toBeTruthy();
  expect(screen.queryByRole("link", { name: "Map" })).toBeNull();
  fireEvent.change(screen.getByLabelText("Code from your therapist"), {
    target: { value: " https://depth.example/#invite/abc-123 " },
  });
  press("Open the invitation");
  await waitFor(() => expect(location.hash).toBe("#invite/abc-123"));
});
