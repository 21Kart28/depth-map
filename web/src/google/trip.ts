// Sign in with Google without any of Google's code on this page: the browser goes to Google and
// comes back with a code, which only this tab can use
const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
const KEY = "depthmap-google";

export const hasGoogle = Boolean(CLIENT_ID);

// "add" is for an account with a password that wants to be opened with Google too
export type Purpose = "sign in" | "add";
export type Code = { code: string; verifier: string };
export type Return = { purpose: Purpose } & (Code | { error: string });

// base64 as it may stand in an address
const encode = (bytes: Uint8Array) =>
  btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

const random = () => encode(crypto.getRandomValues(new Uint8Array(32)));

export async function googleAddress(purpose: Purpose): Promise<string> {
  const verifier = random();
  const state = random();
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  const challenge = encode(new Uint8Array(hash));
  sessionStorage.setItem(KEY, JSON.stringify({ purpose, verifier, state }));
  const query = new URLSearchParams({
    client_id: CLIENT_ID!,
    redirect_uri: `${location.origin}/`,
    response_type: "code",
    // no email, name or picture: Google then sends a number and nothing else
    scope: "openid",
    state,
    nonce: challenge,
    code_challenge: challenge,
    code_challenge_method: "S256",
    // several people can share a computer
    prompt: "select_account",
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${query}`;
}

export const goToGoogle = async (purpose: Purpose) => location.assign(await googleAddress(purpose));

// what Google sent back with the person, if that is how they got here. Changes nothing
export function readReturn(): Return | null {
  const query = new URLSearchParams(location.search);
  if (!hasGoogle || !["state", "code", "error"].some((name) => query.has(name))) return null;
  const sent = JSON.parse(sessionStorage.getItem(KEY) ?? "null");
  // a link that someone else made, or a sign-in that began in another tab
  if (!sent || sent.state !== query.get("state")) {
    const error = "That sign-in did not start in this tab, so nothing was changed. Try again here.";
    return { purpose: "sign in", error };
  }
  const code = query.get("code");
  if (code) return { purpose: sent.purpose, code, verifier: sent.verifier };
  const error =
    query.get("error") === "access_denied"
      ? "You stopped at Google, so nothing was changed."
      : "Google sent you back without a sign-in, so nothing was changed. Try again.";
  return { purpose: sent.purpose, error };
}

// at once, so that a reload, a copied link or the back button has no code in it
export function clearReturn() {
  sessionStorage.removeItem(KEY);
  history.replaceState(null, "", location.pathname + location.hash);
}
