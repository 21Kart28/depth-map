import { type FormEvent, useState } from "react";
import type { Share } from "../api";
import { answers } from "../kinds";
import { backWith } from "./entries";
import { Told } from "./Told";
import type { Client } from "./useClient";

type Props = { client: Client; share: Share; onClose: () => void };

// The themes a therapist may get answers from. Before the first ones are shared, what that means
export function Themes({ client, share, onClose }: Props) {
  const { choices } = client.mine!.sharing;
  const [ticked, setTicked] = useState(() => share.themes.filter((id) => choices.some((choice) => choice.id === id)));
  const [isTold, setTold] = useState(share.themes.length > 0);
  const isFirst = share.themes.length === 0;
  const { therapist } = share;
  // shared once, and hidden since by a theme that is ticked now
  const back = backWith(ticked, client.mine!.entries, share).length;

  async function save() {
    if (await client.setThemes(ticked)) onClose();
  }

  const turn = (id: string) => setTicked(ticked.includes(id) ? ticked.filter((other) => other !== id) : [...ticked, id]);

  if (isFirst && isTold) {
    return <Told therapist={therapist} first="themes" disabled={client.busy !== null} onYes={save} onNo={onClose} />;
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (isTold) save();
    else setTold(true);
  }

  return (
    <form onSubmit={submit}>
      <p>
        Ticking a theme shares no new answer. You decide for each one. {therapist} gets an answer only if
        you share it and every theme on it.
      </p>
      <fieldset className="ticks">
        <legend>Themes in your answers</legend>
        {choices.map(({ id, label, answers: count }) => (
          <label key={id}>
            <input type="checkbox" checked={ticked.includes(id)} onChange={() => turn(id)} />
            {label} <span className="note">{answers(count)}</span>
          </label>
        ))}
      </fieldset>
      <p role="status">
        {back > 0 && `With these themes ${therapist} can read ${answers(back)} again that you shared before.`}
      </p>
      <div className="actions">
        <button type="submit" className="outlined" disabled={client.busy !== null || (isFirst && !ticked.length)}>
          {isFirst ? "Go on" : "Save the themes"}
        </button>
        <button type="button" className="quiet" onClick={onClose}>
          Cancel
        </button>
      </div>
    </form>
  );
}
