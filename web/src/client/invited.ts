// The invitation someone agreed to, for the way to Google and back, which a page does not survive.
// For this tab only
const KEY = "depthmap-invitation";

export const keptInvitation = () => sessionStorage.getItem(KEY);

export function keepInvitation(code: string | null) {
  if (code) sessionStorage.setItem(KEY, code);
  else sessionStorage.removeItem(KEY);
}

// a code as it was typed or pasted, also when it is the whole link
export const codeIn = (typed: string) => typed.trim().split("#invite/").at(-1)!.trim();
