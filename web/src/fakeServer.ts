import { vi } from "vitest";
import { type Session, saveSession } from "./session";

export const QUESTION = { id: "avoid-01", text: "What did you put off this week?" };
export const ENTRY = {
  id: "e1",
  created_at: "2026-12-01T09:00:00Z",
  provider: "fake",
  analysis: {
    themes: ["putting-off-task"],
    tone: { labels: ["uneasy"] },
    reflection: "You wrote that you put off the landlord call.",
    follow_up_question: "What happened right after that?",
  },
};
export const FLAGGED = {
  generated_by_model: false,
  paragraphs: ["This message was written in advance."],
  emergency: "If you are in danger now, call 911.",
  resources_intro: "You can reach a person at any hour of the day:",
  resources: [{ name: "988 Lifeline", contact: "call or text 988" }],
  closing: "Nothing more is asked of you.",
};
export const MAP = {
  themes: [
    {
      id: "putting-off-task",
      label: "Putting things off",
      source: "codebook",
      branch: "actions",
      prompted_count: 0,
      first_seen: "2026-12-01T09:00:00Z",
      last_seen: "2026-12-01T09:00:00Z",
      recurring_since: "2026-12-01T09:00:00Z",
      entry_ids: ["e1"],
      co_occurring: [],
      contradicting_entry_ids: [],
      marks: {},
    },
  ],
  emerging: [],
  branches: [{ id: "actions", label: "What you do", covers: "What you did." }],
  moments: [{ entry_id: "e1", created_at: "2026-12-01T09:00:00Z", text: "I put off the call." }],
  links: [],
};
// one answer as GET /entries lists it
export const listed = (number: number, rest: object = {}) => ({
  id: `e${number}`,
  created_at: "2026-12-01T09:00:00Z",
  question_text: QUESTION.text,
  response: `Answer number ${number}.`,
  follow_up_to: null,
  analysis: ENTRY.analysis,
  ...rest,
});
const NO_MAP = { themes: [], emerging: [], branches: [], moments: [], links: [] };

// jsdom does not lay out the page, so it cannot scroll and has no modal dialogs. Every test starts
// at the page's own address
export function fillInBrowser() {
  history.replaceState(null, "", "/");
  window.scrollTo = vi.fn();
  Element.prototype.scrollIntoView = vi.fn();
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
    this.querySelector("input")?.focus();
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
}

export const refuse = (status: number, error: string, rest: object = {}) =>
  Response.json({ error, detail: "", ...rest }, { status });

// for a text with links in it: matches the element whose whole text is this
export const reads = (text: string) => (_: string, node: Element | null) => node?.textContent === text;

type Override = () => Response | Promise<Response>;
type Known = {
  username: string | null;
  answers: number;
  provider?: string;
  role?: string;
  has_therapist?: boolean;
  was_client?: boolean;
};
const SOMEONE = {
  provider: "fake",
  role: "client",
  made_up_name: null,
  name: null,
  has_therapist: false,
  was_client: false,
};

// the parts of the API the page uses. people is who the server knows, by token; answers replaces
// the reply of one route, such as "POST /entries"
export function fakeServer(answers: Record<string, Override> = {}) {
  const people = new Map<string, Known>();
  let made = 0;

  const fetch = vi.fn(async (url: string, init?: RequestInit): Promise<Response> => {
    const path = new URL(url).pathname;
    const route = `${init?.method ?? "GET"} ${path}`;
    const sent = new Headers(init?.headers).get("Authorization")?.replace("Bearer ", "") ?? "";
    const person = people.get(sent);
    const body = init?.body ? JSON.parse(init.body as string) : {};
    const enter = (who: Known) => {
      const token = `token-${++made}`;
      people.set(token, who);
      return Response.json({ ...SOMEONE, ...who, token }, { status: 201 });
    };

    if (answers[route]) return answers[route]();
    if (route === "GET /health") return Response.json({ provider: "fake", sharing: true });
    if (route === "GET /questions/next") return Response.json(QUESTION);
    if (route === "POST /guests") return enter({ username: null, answers: 0 });
    if (route === "POST /accounts") {
      const role = body.therapist ? "therapist" : "client";
      return enter({ username: body.username, answers: person?.answers ?? 0, role });
    }
    if (route === "POST /sessions") return enter({ username: body.username, answers: 1 });
    if (route === "POST /feedback") return Response.json({}, { status: 201 });
    if (!person) return refuse(401, "not_signed_in");
    if (route === "POST /entries") {
      person.answers++;
      const provider = person.provider ?? "fake";
      return Response.json({ ...ENTRY, id: `e${person.answers}`, provider }, { status: 201 });
    }
    if (route === "POST /me/invite") person.provider = "anthropic";
    if (route === "GET /me" || route === "POST /me/invite") {
      return Response.json({ ...SOMEONE, ...person });
    }
    if (route === "GET /entries") {
      return Response.json(Array.from({ length: person.answers }, (_, n) => listed(person.answers - n)));
    }
    if (route.startsWith("DELETE /entries/")) person.answers--;
    if (route === "GET /me/export") return Response.json({ username: person.username, entries: [] });
    if (route === "GET /map") return Response.json(person.answers ? MAP : NO_MAP);
    if (route === "GET /me/sharing") {
      return Response.json({ allowed: false, choices: [], shares: [], ended: [], views: [] });
    }
    if (route === "DELETE /me/answers") person.answers = 0;
    if (route === "DELETE /me" || route === "DELETE /sessions") people.delete(sent);
    return init?.method === "DELETE"
      ? new Response(null, { status: 204 })
      : Response.json({}, { status: 201 });
  });
  vi.stubGlobal("fetch", fetch);

  return {
    fetch,
    people,
    // this browser was here before
    remember(session: Session, known = true, more: Partial<Known> = {}) {
      saveSession(session);
      if (known) people.set(session.token!, { username: session.username, answers: 1, ...more });
    },
    // "POST /entries token-1" for each request, in order
    log: () =>
      fetch.mock.calls.map(([url, init]) => {
        const token = new Headers(init?.headers).get("Authorization")?.replace("Bearer ", "");
        return [init?.method ?? "GET", new URL(url).pathname, token].filter(Boolean).join(" ");
      }),
    body: (route: string) => {
      const calls = fetch.mock.calls.filter(
        ([url, init]) => `${init?.method} ${new URL(url).pathname}` === route,
      );
      return JSON.parse(calls.at(-1)![1]!.body as string);
    },
  };
}
