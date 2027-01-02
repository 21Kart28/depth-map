export { GoogleButton } from "./GoogleButton";
export { GoogleSettings } from "./GoogleSettings";
export { MoveAnswers } from "./MoveAnswers";
export { type GoogleReturn, useGoogleReturn } from "./useGoogleReturn";

// an account made with Google has a name nobody chose, such as google-3f9a0c11d2e4
export const accountName = (name: string) =>
  /^google-[0-9a-f]{12}$/.test(name) ? "Google account" : name;
