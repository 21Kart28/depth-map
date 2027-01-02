import { useState } from "react";
import { day } from "../kinds";

export type Own = { id: string; created_at: string; question: string; text: string; themes: string[] };

type Props = { name: string; therapist: string; answers: Own[]; released: string[] };

// Both sides of two answers. What the client decides on the left is there, or not, on the right
export function Decides({ name, therapist, answers, released }: Props) {
  const [seen, setSeen] = useState(() => new Set(released));

  function decide(id: string, isSeen: boolean) {
    const next = new Set(seen);
    if (isSeen) next.add(id);
    else next.delete(id);
    setSeen(next);
  }

  const shown = answers.filter((answer) => seen.has(answer.id));
  return (
    <div className="decides">
      <p className="try">Change one. {therapist}'s page follows.</p>
      <section aria-label={`What ${name} sees`}>
        <p className="when">{name}</p>
        <h3>Say it in your own words. Decide who sees it.</h3>
        {answers.map((answer) => {
          const isSeen = seen.has(answer.id);
          return (
            <div key={answer.id} className="own-answer">
              <p className="note">{answer.question}</p>
              <blockquote>{answer.text}</blockquote>
              <div className="switch" role="group" aria-label={`Who sees the answer of ${day(answer.created_at)}`}>
                <button type="button" aria-pressed={isSeen} onClick={() => decide(answer.id, true)}>
                  Let {therapist} see it
                </button>
                <button type="button" aria-pressed={!isSeen} onClick={() => decide(answer.id, false)}>
                  Keep it to myself
                </button>
              </div>
            </div>
          );
        })}
      </section>
      <section aria-label={`What ${therapist} sees`}>
        <p className="when">{therapist}</p>
        <h3>Only what {name} chose to share. There may be more.</h3>
        <div aria-live="polite">
          {shown.map((answer) => (
            <div key={answer.id} className="seen-answer">
              <p className="when">{day(answer.created_at)}</p>
              <blockquote>{answer.text}</blockquote>
              <p className="note">{answer.themes.join(", ")}</p>
            </div>
          ))}
          {shown.length === 0 && <p>No answers.</p>}
        </div>
      </section>
    </div>
  );
}
