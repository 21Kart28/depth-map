import type { Moment } from "./api";
import { day } from "./kinds";

type Props = { moments: Moment[]; yours: Set<string> };

export function PeopleLens({ moments, yours }: Props) {
  const episodes = moments.filter((moment) => moment.relational_episode);
  if (episodes.length === 0) {
    return <p>Nothing here yet. Answers about a moment with another person land here.</p>;
  }
  return (
    <>
      <p className="hint">Software worded these from your answers and can get them wrong.</p>
      <ol className="episodes">
        <li className="heads" aria-hidden="true">
          <span>What you wanted</span>
          <span>What they did</span>
          <span>What you did next</span>
        </li>
        {episodes.map(({ entry_id, created_at, relational_episode: episode }) => (
          <li key={entry_id}>
            <time dateTime={created_at}>
              {day(created_at)}
              {yours.has(entry_id) && ", your answer"}
            </time>
            <p data-head="What you wanted">{episode!.wish}</p>
            <p data-head="What they did">{episode!.response_of_other}</p>
            <p data-head="What you did next">{episode!.response_of_self}</p>
          </li>
        ))}
      </ol>
    </>
  );
}

export function PullsLens({ moments, yours }: Props) {
  const sides = [
    { title: "Reasons to stay the same", quote: (moment: Moment) => moment.sustain_talk },
    { title: "Reasons to change", quote: (moment: Moment) => moment.change_talk },
  ];
  if (!moments.some((moment) => sides.some((side) => side.quote(moment)))) {
    return <p>Nothing here yet. Answers about wanting something to be different land here.</p>;
  }
  return (
    <div className="pulls">
      {sides.map(({ title, quote }) => (
        <section key={title}>
          <h3>{title}</h3>
          <ul>
            {moments.filter(quote).map((moment) => (
              <li key={moment.entry_id}>
                <time dateTime={moment.created_at}>
                  {day(moment.created_at)}
                  {yours.has(moment.entry_id) && ", your answer"}
                </time>
                <blockquote>{quote(moment)}</blockquote>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
