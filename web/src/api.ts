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

export type MapTheme = {
  id: string;
  label: string;
  count: number;
  first_seen: string;
  last_seen: string;
  passages: { entry_id: string; text: string }[];
};

export type MapResponse = { themes: MapTheme[] };

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const reply = await fetch(API_URL + path, init);
  const body = await reply.json();
  if (!reply.ok) throw new Error(body.detail ?? `request failed with ${reply.status}`);
  return body;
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

export function getMap(clientId: string): Promise<MapResponse> {
  return call(`/map?client_id=${encodeURIComponent(clientId)}`);
}

// a flagged answer gets the fixed reply, which has no analysis
export function isSafeResponse(reply: Entry | SafeResponse): reply is SafeResponse {
  return "paragraphs" in reply;
}
