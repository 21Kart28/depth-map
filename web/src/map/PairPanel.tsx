import type { Ref } from "react";
import { day } from "../kinds";
import type { Pair, Scene } from "./scene";
import { type Subject, bothWords } from "./subject";

type Props = {
  subject: Subject;
  scene: Scene;
  pair: Pair;
  heading: Ref<HTMLHeadingElement>;
  onPick: (id: string, entryId?: string) => void;
  onClose: () => void;
};

// the answers that two themes came up in together, and nothing about why
export function PairPanel({ subject, scene, pair, heading, onPick, onClose }: Props) {
  const [a, b] = pair.ids.map((id) => scene.places.find((place) => place.id === id)!);
  const moments = scene.moments.filter((moment) => pair.answers.includes(moment.entry_id)).reverse();
  return (
    <>
      <div className="map-head">
        <h2 ref={heading} tabIndex={-1}>
          {a.label} and {b.label}
        </h2>
        <button type="button" className="text" onClick={onClose}>
          Close
        </button>
      </div>
      <p>{bothWords([a, b], moments.map((moment) => moment.entry_id), subject.askedIn)}</p>
      <ol className="map-answers">
        {moments.map((moment) => (
          <li key={moment.entry_id}>
            <p className="note">
              <time dateTime={moment.created_at}>{day(moment.created_at)}</time>
              {subject.fresh.has(moment.entry_id) && <span className="fresh">new</span>}
            </p>
            <blockquote>{moment.text}</blockquote>
          </li>
        ))}
      </ol>
      <section>
        <h3>All answers about</h3>
        <ul>
          {[a, b].map((place) => (
            <li key={place.id}>
              <button type="button" className="map-row" onClick={() => onPick(place.id)}>
                <span>{place.label}</span>
                <span className="note">{place.moments.length}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </>
  );
}
