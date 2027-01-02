import { worldAt } from "../demo/world";
import { ENTRY, fakeServer } from "../fakeServer";
import { themesOf } from "./entries";

type Overrides = Parameters<typeof fakeServer>[0];

export const ONE = "/me/shares/share-maya";

// A client with the demo's answers and an account of their own, signed in, and a server that keeps
// what they change. themes: what a new answer is sorted into
export function fakeClient(overrides: Overrides = {}, themes = ["putting-off-task"], name = "Maya") {
  const world = worldAt(Date.now());
  const mine = world.mine[name];
  const [share] = mine.sharing.shares;
  const one = `/me/shares/${share.id}`;
  const visible = () =>
    mine.entries
      .filter((entry) => {
        const on = themesOf(entry);
        return on.length > 0 && share.released.includes(entry.id) && on.every((theme) => share.themes.includes(theme));
      })
      .map(({ id }) => id);
  const changed = (change: object) => {
    Object.assign(share, change);
    share.shown = visible();
    return Response.json(share);
  };
  // the themes of one answer. Its sharing is taken back where the therapist would see it only now
  const sort = (id: string) => () => {
    const entry = mine.entries.find((each) => each.id === id)!;
    const before = share.shown.includes(id);
    entry.own_themes = server.body(`PUT /entries/${id}/themes`).themes;
    if (!before && visible().includes(id)) share.released = share.released.filter((each) => each !== id);
    share.shown = visible();
    return Response.json(mine.sharing);
  };
  const sorts = [...mine.entries.map(({ id }) => id), "new"].map((id) => [`PUT /entries/${id}/themes`, sort(id)]);
  const server = fakeServer({
    "GET /me/sharing": () => Response.json(mine.sharing),
    "GET /entries": () => Response.json(mine.entries),
    "GET /questions/next": () => Response.json(mine.question),
    "POST /entries": () => {
      const analysis = { themes, tone: null, reflection: null, follow_up_question: null };
      const entry = { ...ENTRY, id: "new", created_at: new Date().toISOString(), analysis };
      const { response } = server.body("POST /entries");
      mine.entries.unshift({ ...entry, question_text: mine.question!.text, response, follow_up_to: null });
      return Response.json(entry, { status: 201 });
    },
    [`PUT ${one}`]: () => changed({ themes: server.body(`PUT ${one}`).themes }),
    [`PUT ${one}/answers`]: () => {
      const { entry_id, released } = server.body(`PUT ${one}/answers`);
      return changed({
        released: released ? [...share.released, entry_id] : share.released.filter((id) => id !== entry_id),
      });
    },
    [`PUT ${one}/agenda`]: () => {
      const { text } = server.body(`PUT ${one}/agenda`);
      const line = { agenda: text, agenda_at: text && new Date().toISOString(), unsent_agenda_at: null };
      Object.assign(share, line);
      return Response.json({ sent: text !== null, reason: text ? "sent" : "cleared", ...line, safe_response: null });
    },
    [`GET ${one}/preview`]: () => Response.json(world.pages[share.id]),
    [`DELETE ${one}`]: () => {
      mine.sharing.shares = [];
      return new Response(null, { status: 204 });
    },
    ...Object.fromEntries(sorts),
    ...overrides,
  });
  server.remember({ token: "t", username: name, side: "client" }, true, { has_therapist: true, answers: mine.entries.length });
  return { ...server, mine, share };
}
