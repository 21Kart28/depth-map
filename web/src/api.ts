import { savedSession, saveSession } from "./session";

// set when the app is built; the deployed app needs the Render address here
const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type Question = { id: string; text: string; framing?: string };

export type Analysis = {
  themes: string[];
  tone: { labels: string[] };
  reflection: string;
  follow_up_question: string;
};

// how GET /entries lists an answer. One the risk check flagged has no analysis
export type StoredEntry = {
  id: string;
  created_at: string;
  question_text: string;
  response: string;
  follow_up_to: string | null;
  analysis: Analysis | null;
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

export type Branch = { id: string; label: string; covers: string };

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
  relational_episode: {
    wish: string;
    response_of_other: string;
    response_of_self: string;
  } | null;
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
// made_up_name is set only for a made-up person of the demo, who has no username
export type Me = Readers & {
  username: string | null;
  answers: number;
  role: "patient" | "therapist";
  made_up_name: string | null;
};

export type Credentials = { username: string; password: string };

// a theme the person could share, with how many of their answers carry it
export type ThemeChoice = { id: string; label: string; answers: number };

// therapist is null, and expires_at set, until the code has been used
export type Share = {
  id: string;
  therapist: string | null;
  themes: string[];
  answers: number;
  created_at: string;
  accepted_at: string | null;
  expires_at: string | null;
};

export type NewShare = Share & { code: string };

export type View = { therapist: string; viewed_at: string; themes: string[] };

export type MySharing = { allowed: boolean; choices: ThemeChoice[]; shares: Share[]; views: View[] };

// all a therapist knows of a patient before the Map: the id of the share and a name
export type Patient = {
  share_id: string;
  name: string;
  made_up: boolean;
  themes: number;
  shared_since: string;
  changed_at: string;
};

export type SharedTheme = { id: string; label: string };

export type TherapistMap = {
  name: string;
  made_up: boolean;
  themes: SharedTheme[];
  map: MapResponse;
  changed_at: string;
};

export type DemoPerson = { name: string; token: string };
export type DemoPeople = { therapist: DemoPerson; patients: DemoPerson[] };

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
  too_many_requests: `Too many answers came in, ${NOT_SAVED}, and you can send it again in 10 minutes.`,
  daily_limit_reached: `Too many answers came in, ${NOT_SAVED}, and you can send it again tomorrow.`,
  budget_reached: `This month's money for the AI model is used up, ${NOT_SAVED}, but the model is off until next month. Until then the recorded reply below shows what it writes, and the example Map shows how themes add up.`,
  answers_deleted: `Your answers were deleted while this one was being read, ${NOT_SAVED}, and you can send it again.`,
  not_stored: "Your answer could not be saved. It is still in the box.",
  service_unavailable: "The server is busy. Try again in a minute.",
  not_signed_in: "The server no longer knows this browser.",
  username_taken: "That name is taken. Pick another one.",
  already_signed_in: "This browser is signed in already. Reload the page to see the account.",
  wrong_invite_code: "That invite code is not right.",
  wrong_username_or_password: "No account has that name and password.",
  wrong_share_code: "That code is not right, was used before, or is more than 7 days old.",
  sharing_off: "Sharing with a therapist is not turned on here.",
  not_a_therapist: "This is not a therapist's account.",
  made_up: "A made-up person cannot do that.",
  has_answers: "This browser already has answers, so it cannot become a therapist's account.",
};

export const TOO_LATE = `This question can no longer be answered, ${NOT_SAVED}, so you can copy it before you go on.`;

function explain(path: string, status: number, error: string, detail: string): string {
  const counted = ["/accounts", "/sessions", "/me/invite", "/therapist/patients", "/demo"];
  if (error === "too_many_requests" && counted.includes(path)) {
    return "Too many tries. Wait 10 minutes and try again.";
  }
  if (path === "/me/shares" && status === 409) return "You have 10 invites. Take one back first.";
  if (path.startsWith("/me/shares/") && status === 404) return "That invite is gone.";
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
async function call<T>(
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

// these three answer with a token, and from then on this browser is that person
async function enter(path: string, body: object): Promise<void> {
  const { token, username } = await call<Me & { token: string }>(path, "POST", body);
  saveSession({ token, username });
}

let makingGuest: Promise<void> | undefined;

// an answer and an invite code sent at the same moment wait for the same guest. With one each,
// the token of the first would be lost, and with it the way to delete that answer
export const newGuest = () =>
  (makingGuest ??= enter("/guests", {}).finally(() => {
    makingGuest = undefined;
  }));

export const newAccount = (typed: Credentials & { therapist?: boolean }) => enter("/accounts", typed);

export const signIn = ({ username, password }: Credentials) =>
  enter("/sessions", { username, password });

// for a guest or an account, and for a new guest when the server knows nobody here yet
export async function sendInviteCode(invite_code: string): Promise<Me> {
  if (!savedSession()) await newGuest();
  return call<Me>("/me/invite", "POST", { invite_code });
}

export const signOut = () => call<void>("/sessions", "DELETE");

export const getMe = () => call<Me>("/me");

export const getExport = () => call<object>("/me/export");

export const deleteAnswers = () => call<void>("/me/answers", "DELETE");

export const deleteMe = () => call<void>("/me", "DELETE");

export const getHealth = () => call<Health>("/health");

export const getNextQuestion = (skip: string[]) =>
  call<Question>(`/questions/next?${new URLSearchParams(skip.map((id) => ["skip", id]))}`);

export const postEntry = (to: AnswerTo, response: string) =>
  call<Entry | SafeResponse>("/entries", "POST", { ...to, response });

// the most the server lists at once
export const LISTED = 100;

export const getEntries = () => call<StoredEntry[]>(`/entries?limit=${LISTED}`);

export const deleteEntry = (id: string) => call<void>(`/entries/${id}`, "DELETE");

export const postFeedback = (text: string) => call<unknown>("/feedback", "POST", { text });

export const getMap = () => call<MapResponse>("/map");

export const postMapAction = (action: MapAction) => call<unknown>("/map/actions", "POST", action);

export const getSharing = (token?: string) => call<MySharing>("/me/sharing", "GET", undefined, token);

export const postShare = (themes: string[], token?: string) =>
  call<NewShare>("/me/shares", "POST", { themes }, token);

export const putShare = (id: string, themes: string[], token?: string) =>
  call<Share>(`/me/shares/${id}`, "PUT", { themes }, token);

export const deleteShare = (id: string, token?: string) =>
  call<void>(`/me/shares/${id}`, "DELETE", undefined, token);

// what the therapist gets for this share. Looking at it is not logged
export const getSharePreview = (id: string, token?: string) =>
  call<TherapistMap>(`/me/shares/${id}/preview`, "GET", undefined, token);

export const getPatients = (token?: string) =>
  call<Patient[]>("/therapist/patients", "GET", undefined, token);

export const postPatient = (code: string, token?: string) =>
  call<Patient>("/therapist/patients", "POST", { code }, token);

// the server writes each of these into the log that the patient can read
export const getPatientMap = (shareId: string, token?: string) =>
  call<TherapistMap>(`/therapist/patients/${shareId}/map`, "GET", undefined, token);

export const deletePatient = (shareId: string, token?: string) =>
  call<void>(`/therapist/patients/${shareId}`, "DELETE", undefined, token);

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
