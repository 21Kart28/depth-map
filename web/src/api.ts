import { keepGuest } from "./google/guests";
import { savedSession, saveSession, sideOf } from "./session";

// set when the app is built; the deployed app needs the Render address here
const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type Question = { id: string; text: string; framing?: string };

// what someone wanted from another person, what that person did, and what they did. Worded by the model
export type Episode = { wish: string; response_of_other: string; response_of_self: string };

export type Analysis = {
  themes: string[];
  relational_episode?: Episode | null;
  // quotes from the answer, for and against a change
  change_talk?: string | null;
  sustain_talk?: string | null;
  // null for someone with a therapist, to whom no model writes back
  tone: { labels: string[] } | null;
  reflection: string | null;
  follow_up_question: string | null;
};

// how GET /entries lists an answer. One the risk check flagged has no analysis
export type StoredEntry = {
  id: string;
  created_at: string;
  question_text: string;
  response: string;
  follow_up_to: string | null;
  // what sorted it: the name of a model, or "fake" for the keyword program
  provider?: string;
  analysis: Analysis | null;
  // the themes its writer gave it instead of the ones in the analysis
  own_themes?: string[] | null;
};

export type Entry = { id: string; created_at: string; provider: string; analysis: Analysis };

// what an answer is to: a question from the bank, or the one the model asked back about an entry
export type AnswerTo = { question_id: string } | { follow_up_to: string };

export type CrisisHelp = {
  emergency: string;
  resources_intro: string;
  resources: { name: string; contact: string }[];
};

export type SafeResponse = CrisisHelp & {
  generated_by_model: false;
  paragraphs: string[];
  closing: string;
};

// clinical is the name on a therapist's page, and null where that is the same
export type Branch = { id: string; label: string; clinical: string | null; covers: string };

export type Effect = "helped" | "hindered" | "both" | "neither";

export type MapTheme = {
  id: string;
  label: string;
  source: "codebook" | "clinician";
  branch: string | null;
  count: number;
  prompted_count: number;
  first_seen: string;
  last_seen: string;
  recurring_since: string | null;
  entry_ids: string[];
  co_occurring: { id: string; label: string; entry_ids: string[] }[];
  contradicting_entry_ids: string[];
  marks: Record<string, Effect>;
};

export type Moment = {
  entry_id: string;
  created_at: string;
  question_text: string;
  text: string;
  client_emotion: string | null;
  relational_episode: Episode | null;
  change_talk: string | null;
  sustain_talk: string | null;
};

export type MapLink = { source: string; target: string; label: string; drawn_at: string };

export type MapResponse = {
  themes: MapTheme[];
  emerging: MapTheme[];
  branches: Branch[];
  moments: Moment[];
  links: MapLink[];
};

export type MapAction =
  | { action: "mark"; theme_id: string; entry_ids: string[]; effect: Effect }
  | { action: "link"; theme_id: string; into: string; label: string }
  | { action: "unlink"; theme_id: string; into: string }
  | { action: "rename"; theme_id: string; label: string }
  | { action: "retire" | "add"; theme_id: string };

// provider writes the reply; risk_check is the model that only looks for danger, if there is one
export type Readers = { provider: string; risk_check?: string | null };
export type Health = Readers & { sharing: boolean };
// made_up_name is set only for a made-up person of the demo, who has no username. name is what someone
// typed as the name other people see
export type Me = Readers & {
  username: string | null;
  name: string | null;
  answers: number;
  role: "client" | "therapist";
  made_up_name: string | null;
  has_therapist: boolean;
  // had one once, and has the answers of that time still
  was_client: boolean;
};

export type Credentials = { username: string; password: string };

// a theme a client could share, with how many of their answers carry it
export type ThemeChoice = { id: string; label: string; clinical: string | null; answers: number };

// one share as the client sees it. A day is YYYY-MM-DD, a time a full timestamp: day() takes both
export type Share = {
  id: string;
  therapist: string;
  themes: string[];
  // ids of the answers the client shared, and of those the therapist sees right now. An answer is in
  // the first and not in the second while one of its themes is not shared
  released: string[];
  shown: string[];
  emergency: string;
  // the client said yes to this version of the text, at created_at
  consent_version: string;
  created_at: string;
  last_session_on: string | null;
  next_session_on: string | null;
  agreed: string | null;
  agreed_at: string | null;
  agenda: string | null;
  agenda_at: string | null;
  // when the danger check held a line back, until the next one is sent or the session has been
  unsent_agenda_at: string | null;
};

export type View = { therapist: string; viewed_at: string; themes: string[] };

// allowed: whether this person may accept an invitation. ended: what a therapist ended in the last
// 30 days
export type MySharing = {
  allowed: boolean;
  choices: ThemeChoice[];
  shares: Share[];
  ended: { therapist: string; ended_at: string }[];
  views: View[];
};

export type AgendaReply = {
  sent: boolean;
  // flagged: no line of this client is left with the therapist. not_checked: an earlier one stays
  reason: "sent" | "cleared" | "flagged" | "not_checked";
  agenda: string | null;
  agenda_at: string | null;
  unsent_agenda_at: string | null;
  safe_response: SafeResponse | null;
  lines: CrisisHelp | null;
};

export type Invitation = { id: string; emergency: string; created_at: string; expires_at: string };
// the code is in no other reply and cannot be asked for again
export type NewInvitation = Invitation & { code: string };
// what someone with the code reads before they have an account
export type OpenInvitation = { therapist: string; made_up: boolean; emergency: string; expires_at: string };

// one client in a therapist's list. The share's id stands for the client
export type ClientRow = {
  share_id: string;
  name: string;
  made_up: boolean;
  last_session_on: string | null;
  next_session_on: string | null;
  answers: number;
  new_answers: number;
  // stopped: the client ended it at stopped_on, and the page is gone. The row stays for 30 days
  state: "sharing" | "nothing_shared" | "stopped";
  stopped_on: string | null;
  // another one as soon as the client's page shows something else. null once the page is gone
  version: string | null;
};

export type ThemeKind = "pattern" | "area" | "helped" | "change" | "feeling";

// clinical is null where the two names are the same, and for a theme the client added
export type PageTheme = { id: string; label: string; clinical: string | null; kind: ThemeKind };

export type PageAnswer = {
  id: string;
  created_at: string;
  question: string;
  text: string;
  themes: string[];
  // the client picked a theme that the model had not found
  sorted_by_client: boolean;
  // the ones of these themes that the question asks about
  asked: string[];
  marks: Record<string, Effect>;
  follow_up_to: string | null;
  // worded by the model. change and sustain are quotes from the answer
  moment: Episode | null;
  change: string | null;
  sustain: string | null;
};

// A recurring theme: 3 answers or more, over 14 days or more. asked is how many of them followed a
// question about it, and the same as count when it only came up that way
export type Again = {
  theme: string;
  count: number;
  asked: number;
  last_on: string;
  marks: Record<Effect | "unmarked", number>;
  // oldest first
  answers: string[];
};

// first_on, last_on and Again.last_on are created_at of the answer they stand for, so the page shows
// the same day for an answer everywhere
export type Brief = {
  since: string | null;
  total: number;
  first_on: string | null;
  last_on: string | null;
  // newest first. Empty while there is no last session: then nothing can be called new
  new: string[];
  // themes that no shared answer had before the last session, and that the question of their oldest
  // answer did not ask about. Empty when there is no answer from before to compare with
  first_themes: string[];
  // every recurring theme of the map has its row in one of these two: areas are the parts of life
  // such as work, recurring is the rest. Most answers first, then fewest asked about, then newest
  recurring: Again[];
  areas: Again[];
  // newest first, one line for each answer. theme is the one that helped, or the opposite one
  different: { answer: string; theme: string; why: "helped" | "other way" }[];
  moments: number;
  change: number;
};

// what a therapist reads about one client, and what the client can look at first
export type ClientPage = {
  share_id: string;
  name: string;
  made_up: boolean;
  last_session_on: string | null;
  next_session_on: string | null;
  agreed: string | null;
  agreed_at: string | null;
  // null when there is no line, and also when one was withheld
  agenda: string | null;
  agenda_at: string | null;
  // most answers first
  themes: PageTheme[];
  // oldest first
  answers: PageAnswer[];
  brief: Brief;
  map: MapResponse;
  // what the list has for this client too. Once the two differ the page has to be read again
  version: string;
};

// what the therapist types on a client's page. What is left out stays as it is
export type Typed = {
  last_session_on?: string | null;
  next_session_on?: string | null;
  agreed?: string | null;
};
export type Sessions = Pick<
  ClientPage,
  "last_session_on" | "next_session_on" | "agreed" | "agreed_at" | "agenda" | "agenda_at" | "brief" | "version"
>;

export type DemoPerson = { name: string; token: string };
// the ids of these people's answers and shares are the ones in demo/snapshot.json behind this prefix
export type DemoPeople = { prefix: string; therapist: DemoPerson; clients: DemoPerson[] };

export class ApiError extends Error {
  status: number;
  // sent with every error on an answer
  help?: CrisisHelp;

  constructor(status: number, message: string, help?: CrisisHelp) {
    super(message);
    this.status = status;
    this.help = help;
  }
}

export const isUnknownToken = (failure: unknown) =>
  failure instanceof ApiError && failure.status === 401;

const BROKEN = "Something went wrong on the server. Try again in a minute.";
const NOT_SAVED = "so your answer was not saved. It is still in the box";

const MESSAGES: Record<string, string> = {
  too_many_requests: "Not saved yet: too many tries from here. Your text is still in the box. Try again in 10 minutes.",
  daily_limit_reached: `Too many answers came in, ${NOT_SAVED}, and you can send it again tomorrow.`,
  budget_reached: `This month's money for the AI model is used up, ${NOT_SAVED}, but the model is off until next month. Until then a recorded reply under Settings shows what it writes, and the example Map shows how themes add up.`,
  answers_deleted: `Your answers were deleted while this one was being read, ${NOT_SAVED}, and you can send it again.`,
  not_stored: "Your answer could not be saved. It is still in the box.",
  service_unavailable: "The server is busy. Try again in a minute.",
  not_signed_in: "The server no longer knows this browser.",
  username_taken: "That name is taken. Pick another one.",
  already_signed_in: "This browser is signed in already. Reload the page to see the account.",
  wrong_invite_code: "That invite code is not right.",
  wrong_username_or_password: "No account has that name and password.",
  wrong_invitation: "This invitation is not open. It may have been used, taken back, or be more than 7 days old. Ask your therapist for a new one.",
  name_needed: "An invitation needs an account, so that you can come back to your answers.",
  theme_not_shared: "This answer stays with you, because it has a theme you do not share.",
  not_shareable: "This answer stays with you. It cannot be shared on its own.",
  example_full: "This demo has taken all the answers it takes. Nothing was sent.",
  no_replies: "No model writes back to someone who has a therapist here.",
  sharing_off: "Inviting real clients is switched off in this version.",
  not_a_therapist: "This is not a therapist's account.",
  no_map: "A therapist's account has no Map, so nothing was moved.",
  made_up: "A made-up person cannot do that.",
  has_answers: "This browser already has answers, so it cannot become a therapist's account.",
  google_sign_in_failed: "Google did not confirm this sign-in. It may have taken too long. Try again.",
  google_unavailable: "Google sign-in does not work right now, and nothing was changed. Try again in a minute, or go on without Google.",
  google_account_in_use: "That Google account opens another account here, so nothing was changed.",
  only_way_in: "This account has no password, so Google is the only way in.",
  wrong_password: "That password is not right.",
};

export const TOO_LATE = `This question can no longer be answered, ${NOT_SAVED}, so you can copy it before you go on.`;

function explain(path: string, status: number, error: string, detail: string): string {
  // the demo starts with the first thing a visitor changes in it
  if (error === "too_many_requests" && path === "/demo") {
    return "Not saved yet: too many tries from here. Try again in 10 minutes.";
  }
  // everything else that has a limit takes no answer
  if (error === "too_many_requests" && path !== "/entries") {
    return "Too many tries. Wait 10 minutes and try again.";
  }
  if (path === "/therapist/invitations" && status === 409) {
    return "You have 20 open invitations. Take one back first.";
  }
  if (error === "not_found" && path.startsWith("/me/shares/")) return "You no longer share with this therapist.";
  if (error === "not_found" && path.startsWith("/therapist/clients/")) return "This client no longer shares with you.";
  // most likely the earlier answer it is about was deleted in another tab
  if (path === "/entries" && ["not_found", "conflict"].includes(error)) return TOO_LATE;
  if (path === "/entries" && status === 503) {
    return "The server is busy, and your answer is still in the box. Try again in a minute.";
  }
  if (status === 422) return `The server did not take that: ${detail}.`;
  if (status === 502) return `The analysis failed, ${NOT_SAVED}, and you can send it again.`;
  return MESSAGES[error] ?? BROKEN;
}

// token says whose request it is. The demo gives the token of a made-up person, or null for
// nobody, and so its calls never read the visitor's own session
export async function call<T>(
  path: string,
  method = "GET",
  body?: object,
  token = savedSession()?.token,
): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers["Content-Type"] = "application/json";
  let reply: Response;
  try {
    reply = await fetch(API_URL + path, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new Error("Could not reach the server. Check your connection and try again.");
  }
  if (!reply.ok) {
    // the host can send an error of its own, as an HTML page
    const { error, detail, ...rest } = await reply.json().catch(() => ({}));
    const message = error ? explain(path, reply.status, error, detail) : BROKEN;
    throw new ApiError(reply.status, message, rest.resources && rest);
  }
  return reply.status === 204 ? (undefined as T) : reply.json();
}

type Entered = Me & { token: string; guest_answers?: number };

// these answer with a token, and from then on this browser is that person
export async function enter(path: string, body: object): Promise<void> {
  const before = savedSession();
  const entered = await call<Entered>(path, "POST", body);
  const { token, username, guest_answers } = entered;
  // a guest who makes an account goes on where they were
  const wasGuest = before?.token && !before.username && path === "/accounts";
  saveSession({ token, username, side: sideOf(entered, wasGuest ? "journal" : undefined) });
  // only the token from before opens what the guest wrote
  if (before?.token && username && guest_answers) keepGuest(before.token, username, guest_answers);
}

let makingGuest: Promise<void> | undefined;

// an answer and an invite code sent at the same moment wait for the same guest. With one each,
// the token of the first would be lost, and with it the way to delete that answer
export const newGuest = () =>
  (makingGuest ??= enter("/guests", {}).finally(() => {
    makingGuest = undefined;
  }));

// name: what other people see
export const newAccount = (typed: Credentials & { therapist?: boolean; name?: string }) => enter("/accounts", typed);

export const signIn = ({ username, password }: Credentials) =>
  enter("/sessions", { username, password });

// for a guest or an account, and for a new guest when the server knows nobody here yet
export async function sendInviteCode(invite_code: string): Promise<Me> {
  if (!savedSession()) await newGuest();
  return call<Me>("/me/invite", "POST", { invite_code });
}

export const signOut = () => call<void>("/sessions", "DELETE");

export const getMe = () => call<Me>("/me");

export const putName = (name: string) => call<Me>("/me/name", "PUT", { name });

export const getExport = () => call<object>("/me/export");

export const deleteAnswers = () => call<void>("/me/answers", "DELETE");

export const deleteMe = () => call<void>("/me", "DELETE");

export const getHealth = () => call<Health>("/health");

const asked = (skip: string[]) =>
  `/questions/next?${new URLSearchParams(skip.map((id) => ["skip", id]))}`;

export const getNextQuestion = (skip: string[]) =>
  call<Question>(asked(skip));

export const postEntry = (to: AnswerTo, response: string) =>
  call<Entry | SafeResponse>("/entries", "POST", { ...to, response });

// the most the server lists at once
export const LISTED = 100;

export const getEntries = () => call<StoredEntry[]>(`/entries?limit=${LISTED}`);

export const deleteEntry = (id: string) => call<void>(`/entries/${id}`, "DELETE");

export const postFeedback = (text: string) => call<unknown>("/feedback", "POST", { text });

export const getMap = () => call<MapResponse>("/map");

export const postMapAction = (action: MapAction) => call<unknown>("/map/actions", "POST", action);

// Asks the server as one person: the account of this browser, or a made-up person of the demo
export type Ask = <T>(path: string, method?: string, body?: object) => Promise<T>;

export const askAsMe: Ask = (path, method, body) => call(path, method, body);

// what someone who answers for a therapist can do
export const clientCalls = (ask: Ask) => ({
  getSharing: () => ask<MySharing>("/me/sharing"),
  getEntries: () => ask<StoredEntry[]>(`/entries?limit=${LISTED}`),
  getNextQuestion: (skip: string[]) => ask<Question>(asked(skip)),
  postEntry: (question_id: string, response: string) =>
    ask<Entry | SafeResponse>("/entries", "POST", { question_id, response }),
  deleteEntry: (id: string) => ask<void>(`/entries/${id}`, "DELETE"),
  // the themes of one answer, or null for the ones the model found. Taking a theme off shows the
  // therapist nothing new: where it would, the server takes the sharing of that answer back
  putSort: (id: string, themes: string[] | null) => ask<MySharing>(`/entries/${id}/themes`, "PUT", { themes }),
  putThemes: (share: string, themes: string[]) => ask<Share>(`/me/shares/${share}`, "PUT", { themes }),
  putRelease: (share: string, entry_id: string, released: boolean) =>
    ask<Share>(`/me/shares/${share}/answers`, "PUT", { entry_id, released }),
  // null takes the line back
  putAgenda: (share: string, text: string | null) =>
    ask<AgendaReply>(`/me/shares/${share}/agenda`, "PUT", { text }),
  deleteShare: (share: string) => ask<void>(`/me/shares/${share}`, "DELETE"),
  // the page the therapist of this share gets. Looking at it is not logged
  getPreview: (share: string) => ask<ClientPage>(`/me/shares/${share}/preview`),
});

// what a therapist can do with the clients they have
export const therapistCalls = (ask: Ask) => ({
  getClients: () => ask<ClientRow[]>("/therapist/clients"),
  // the server writes each of these into the log that the client can read. One that is open and
  // only reads what changed is still the same opening
  getClient: (share: string, isOpen = false) =>
    ask<ClientPage>(`/therapist/clients/${share}${isOpen ? "?is_open=true" : ""}`),
  putClient: (share: string, typed: Typed) => ask<Sessions>(`/therapist/clients/${share}`, "PUT", typed),
  deleteClient: (share: string) => ask<void>(`/therapist/clients/${share}`, "DELETE"),
});

export const getInvitations = () => call<Invitation[]>("/therapist/invitations");

// told: the therapist has told the client what the invitation is, and that it is optional
export const postInvitation = (emergency: string) =>
  call<NewInvitation>("/therapist/invitations", "POST", { emergency, told: true });

export const deleteInvitation = (id: string) => call<void>(`/therapist/invitations/${id}`, "DELETE");

// before there is an account, so without a token
export const getInvitation = (code: string) =>
  call<OpenInvitation>(`/invitations/${encodeURIComponent(code)}`, "GET", undefined, null);

// consent_version: the text the person read before
export const acceptInvitation = (code: string, consent_version: string) =>
  call<Share>("/me/therapist", "POST", { code, consent_version });

let makingDemo: Promise<DemoPeople> | undefined;

// two calls at the same moment get the same made-up people, as with newGuest
export const newDemo = () =>
  (makingDemo ??= call<DemoPeople>("/demo", "POST", {}, null).finally(() => {
    makingDemo = undefined;
  }));

// a flagged answer gets the fixed reply, which has no analysis
export function isSafeResponse(reply: Entry | SafeResponse): reply is SafeResponse {
  return "paragraphs" in reply;
}
