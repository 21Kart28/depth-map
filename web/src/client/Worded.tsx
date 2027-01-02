import type { StoredEntry } from "../api";

type Props = { entry: StoredEntry; therapist?: string; isSeen: boolean };

// the therapist gets it only with the themes it was made with
export const isWorded = ({ analysis }: StoredEntry) =>
  Boolean(analysis?.relational_episode || analysis?.change_talk || analysis?.sustain_talk);

// What goes to the therapist with an answer and is not in the client's own sentences, or was picked
// out of them: the client reads it before they decide
export function Worded({ entry, therapist, isSeen }: Props) {
  const { relational_episode: episode, change_talk, sustain_talk } = entry.analysis ?? {};
  if (!isWorded(entry)) return null;
  return (
    <section aria-label="Worded by AI" className="worded">
      <h3>
        Worded by AI
        {therapist && (isSeen ? `, ${therapist} sees this too` : `, ${therapist} gets this too if you share the answer`)}
      </h3>
      <dl>
        {episode && (
          <>
            <dt>You wanted</dt>
            <dd>{episode.wish}</dd>
            <dt>The other person</dt>
            <dd>{episode.response_of_other}</dd>
            <dt>You</dt>
            <dd>{episode.response_of_self}</dd>
          </>
        )}
        {change_talk && (
          <>
            <dt>Your words for a change</dt>
            <dd>"{change_talk}"</dd>
          </>
        )}
        {sustain_talk && (
          <>
            <dt>Your words against it</dt>
            <dd>"{sustain_talk}"</dd>
          </>
        )}
      </dl>
      {therapist && <p>If this is wrong, take off a theme that does not fit. This wording goes with it.</p>}
    </section>
  );
}
