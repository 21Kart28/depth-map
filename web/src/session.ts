// The token is the only key to someone's answers. When the server no longer takes it, an account
// keeps its name here, so the page asks that person to sign in and does not start a new guest
export type Session = {
  token: string | null;
  username: string | null;
  // what this person has here, so that the right screens show before the server has answered. An
  // older version of the page kept none, and everyone had a journal then
  side?: Side;
};

// none: an account that no therapist is connected to, and that has written nothing
export type Side = "therapist" | "client" | "journal" | "none";

type Who = {
  username: string | null;
  role: string;
  has_therapist?: boolean;
  was_client?: boolean;
  answers: number;
};

// before: what it was until now. Someone who deletes the answers in their journal still has one. A
// client who stopped sharing keeps the client's screens with their answers, in every browser
export function sideOf(me: Who, before?: Side): Side {
  if (me.role === "therapist") return "therapist";
  if (me.has_therapist || (me.was_client && me.answers > 0)) return "client";
  return me.username && me.answers === 0 && before !== "journal" ? "none" : "journal";
}

const KEY = "depthmap-session";
const GUEST = "depthmap-guest";

export function savedSession(): Session | null {
  return JSON.parse(localStorage.getItem(KEY) ?? "null");
}

export function saveSession(session: Session | null) {
  if (session) localStorage.setItem(KEY, JSON.stringify(session));
  else localStorage.removeItem(KEY);
}

// only the token that was refused: another request may have got a new one in the meantime
export function dropToken(token?: string | null) {
  const session = savedSession();
  if (!session || session.token !== token) return;
  saveSession(session.username ? { ...session, token: null } : null);
}

// someone who went on without an account is not asked to sign in at each visit
export const choseGuest = () => localStorage.getItem(GUEST) !== null;

export function chooseGuest(chosen: boolean) {
  if (chosen) localStorage.setItem(GUEST, "yes");
  else localStorage.removeItem(GUEST);
}
