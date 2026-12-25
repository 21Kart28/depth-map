// The token is the only key to someone's answers. When the server no longer takes it, an account
// keeps its name here, so the page asks that person to sign in and does not start a new guest
export type Session = { token: string | null; username: string | null };

const KEY = "depthmap-session";

export function savedSession(): Session | null {
  return JSON.parse(localStorage.getItem(KEY) ?? "null");
}

export function saveSession(session: Session | null) {
  if (session) localStorage.setItem(KEY, JSON.stringify(session));
  else localStorage.removeItem(KEY);
}

export function dropToken() {
  const username = savedSession()?.username;
  saveSession(username ? { token: null, username } : null);
}
