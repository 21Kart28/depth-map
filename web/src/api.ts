// set when the app is built; the deployed app needs the Render address here
const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export type Question = { id: string; text: string; framing?: string };

export type Analysis = {
  themes: string[];
  tone: { labels: string[] };
  reflection: string;
  follow_up_question: string;
};

export type Entry = { id: string; created_at: string; analysis: Analysis };

export type SafeResponse = {
  generated_by_model: false;
  paragraphs: string[];
  emergency: string;
  resources_intro: string;
  resources: { name: string; contact: string }[];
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

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(API_URL + path, init);
  } catch {
    throw new Error("Could not reach the server. Check your connection and try again.");
  }
  if (reply.ok) return reply.json();
  if (reply.status === 429) {
    const { error } = await reply.json().catch(() => ({}));
    const wait = error === "daily_limit_reached" ? "tomorrow" : "in 10 minutes";
    throw new Error(
      `Too many answers came in, so yours was not saved. It is still in the box, and you can send it again ${wait}.`,
    );
  }
  // the host can send a 502 of its own, as an HTML page; the API's means the analysis failed
  if (reply.status === 502 && reply.headers.get("content-type")?.includes("json")) {
    throw new Error(
      "The analysis failed, so your answer was not saved. It is still in the box, and you can send it again.",
    );
  }
  throw new Error("Something went wrong on the server. Try again in a minute.");
}

export function getHealth(): Promise<{ provider: string }> {
  return call("/health");
}

export function getNextQuestion(clientId: string): Promise<Question> {
  return call(`/questions/next?client_id=${encodeURIComponent(clientId)}`);
}

export function postEntry(
  clientId: string,
  questionId: string,
  response: string,
): Promise<Entry | SafeResponse> {
  return call("/entries", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_id: clientId, question_id: questionId, response }),
  });
}

export function postFeedback(clientId: string, text: string): Promise<unknown> {
  return call("/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_id: clientId, text }),
  });
}

export async function getMap(clientId: string): Promise<MapResponse> {
  const map = await call<MapResponse>(`/map?client_id=${encodeURIComponent(clientId)}`);
  // the API and this page deploy separately, so for a few minutes the API can be the older one
  return { ...map, emerging: map.emerging ?? [], branches: map.branches ?? [], moments: map.moments ?? [], links: map.links ?? [] };
}

export function postMapAction(clientId: string, action: MapAction): Promise<unknown> {
  return call("/map/actions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_id: clientId, ...action }),
  });
}

// a flagged answer gets the fixed reply, which has no analysis
export function isSafeResponse(reply: Entry | SafeResponse): reply is SafeResponse {
  return "paragraphs" in reply;
}
