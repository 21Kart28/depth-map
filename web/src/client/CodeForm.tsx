import type { FormEvent } from "react";
import { go } from "../shell/address";
import { codeIn } from "./invited";

// for someone who has the code and not the link
export function CodeForm() {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = codeIn(new FormData(event.currentTarget).get("code") as string);
    if (code) go(`invite/${encodeURIComponent(code)}`);
  }

  return (
    <form className="account-form code-form" onSubmit={submit}>
      <div className="field">
        <label htmlFor="code">Code from your therapist</label>
        <input id="code" name="code" autoComplete="off" autoCapitalize="none" spellCheck={false} maxLength={200} required />
      </div>
      <button type="submit" className="outlined">
        Open the invitation
      </button>
    </form>
  );
}
