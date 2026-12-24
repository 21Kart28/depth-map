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
  passages: { entry_id: string; created_at: string; text: string }[];
};

export type MapResponse = { themes: MapTheme[] };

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

export function getMap(clientId: string): Promise<MapResponse> {
  return call(`/map?client_id=${encodeURIComponent(clientId)}`);
}

// a flagged answer gets the fixed reply, which has no analysis
export function isSafeResponse(reply: Entry | SafeResponse): reply is SafeResponse {
  return "paragraphs" in reply;
}
