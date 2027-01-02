import { type Ref, useState } from "react";

type Props = {
  // null for someone who is not signed in
  name: string | null;
  hasAnswers: boolean;
  // the page has the part where this person picks what a therapist sees
  sharing: boolean;
  disabled: boolean;
  button: Ref<HTMLButtonElement>;
  onSignIn: () => void;
  onSignOut: () => void;
  onGo: (heading: string) => void;
};

export function AccountButton(props: Props) {
  const { name, hasAnswers, sharing, disabled, button, onSignIn, onSignOut, onGo } = props;
  const [open, setOpen] = useState(false);
  const shown = open && name !== null && !disabled;

  function pick(step: () => void) {
    setOpen(false);
    step();
  }

  return (
    // Safari gives a clicked button no focus. It goes to this div instead, and the panel stays open
    <div
      className="account"
      tabIndex={-1}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !shown) return;
        setOpen(false);
        event.currentTarget.querySelector("button")!.focus();
      }}
    >
      <button
        type="button"
        className="outlined"
        ref={button}
        disabled={disabled}
        aria-label={name ? `Signed in as ${name}` : undefined}
        aria-expanded={name ? shown : undefined}
        onClick={() => (name ? setOpen(!open) : onSignIn())}
      >
        {name ?? "Sign in"}
      </button>
      {shown && (
        <div className="account-panel">
          {hasAnswers && (
            <button type="button" onClick={() => pick(() => onGo("your-answers"))}>
              Your answers
            </button>
          )}
          {sharing && (
            <button type="button" onClick={() => pick(() => onGo("sharing"))}>
              Sharing
            </button>
          )}
          <button type="button" onClick={() => pick(() => onGo("your-data"))}>
            Your data
          </button>
          <button type="button" onClick={() => pick(onSignOut)}>
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
