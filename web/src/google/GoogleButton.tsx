import { useId } from "react";
import g from "./g.svg";
import "./google.css";
import { type Purpose, goToGoogle, hasGoogle } from "./trip";

type Props = { purpose: Purpose; describedBy?: string; disabled?: boolean };

// Google's rules for its button: their G in their colors, one of their three texts, and their
// colors for the light and the dark one. https://developers.google.com/identity/branding-guidelines
export function GoButton({ purpose, describedBy, disabled }: Props) {
  return (
    <button
      type="button"
      className="google-button"
      aria-describedby={describedBy}
      disabled={disabled}
      onClick={() => goToGoogle(purpose)}
    >
      <img src={g} alt="" width="20" height="20" />
      Continue with Google
    </button>
  );
}

export function GoogleButton({ disabled }: { disabled?: boolean }) {
  const note = useId();
  if (!hasGoogle) return null;
  return (
    <div className="google-sign-in">
      <GoButton purpose="sign in" describedBy={note} disabled={disabled} />
      <p id={note} className="google-small">
        Google will know that you use this site. It gives us a number for you, and no name or email.
      </p>
    </div>
  );
}
