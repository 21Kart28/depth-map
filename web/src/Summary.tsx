import { type ReactNode, useEffect, useRef, useState } from "react";
import type { MapResponse, MapTheme, Moment } from "./api";
import { answers, day } from "./kinds";

const MOST_THEMES = 5;
const QUOTES = 2;
// five themes with two quotes of this length still fit one page
const QUOTE_LENGTH = 160;

type Props = { map: MapResponse; madeUp: boolean; onClose: () => void };

// one page to print, counted from the Map. No model writes any of it
export function Summary({ map, madeUp, onClose }: Props) {
  const [leftOut, setLeftOut] = useState<string[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const { moments } = map;
  const [first, last] = [moments[0].created_at, moments[moments.length - 1].created_at];
  const themes = withQuotes(map);

  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView();
  }, []);

  // what is left out stays on the screen, to be ticked again, and is not printed
  const tick = (key: string, name: string) => (
    <input
      type="checkbox"
      aria-label={`Print ${name}`}
      checked={!leftOut.includes(key)}
      onChange={() =>
        setLeftOut(leftOut.includes(key) ? leftOut.filter((other) => other !== key) : [...leftOut, key])
      }
    />
  );
  const look = (key: string) => (leftOut.includes(key) ? "left-out" : undefined);

  return (
    <main className="summary">
      <div className="on-screen">
        <div className="choices">
          <button type="button" onClick={() => window.print()}>
            Print
          </button>
          <button type="button" className="outlined" onClick={onClose}>
            Back to the Map
          </button>
        </div>
        <p className="hint">
          Untick what you do not want on the paper. Some of your answers may not be included.
        </p>
      </div>
      <h1 ref={heading} tabIndex={-1}>
        What keeps coming back in my answers
      </h1>
      <p>
        {withYear(first)} to {withYear(last)}. {answers(moments.length)}.
        {madeUp && " This is an example. The person and the answers are made up."}
      </p>
      {themes.map(({ theme, quotes }) => (
        <section key={theme.id} className={look(theme.id)}>
          <Row tick={tick(theme.id, theme.label)}>
            <h2>{theme.label}</h2>
            <p>
              In {theme.entry_ids.length} of {answers(moments.length)}, {day(theme.first_seen)} to{" "}
              {day(theme.last_seen)}.
              {theme.prompted_count > 0 &&
                ` In ${theme.prompted_count} of them, the question may have brought it up.`}
              {myMarks(theme)}
            </p>
          </Row>
          {quotes.map((moment) => {
            const key = `${theme.id} ${moment.entry_id}`;
            return (
              <div key={key} className={look(key)}>
                <Row tick={tick(key, `the answer of ${day(moment.created_at)}`)}>
                  <blockquote>
                    <span className="note">{day(moment.created_at)}</span> {short(moment.text)}
                  </blockquote>
                </Row>
              </div>
            );
          })}
        </section>
      ))}
      <h2>What I want to talk about</h2>
      <div className="blank" />
      <p className="note">Sorted by software, which misses themes. Not an assessment.</p>
    </main>
  );
}

const withYear = (iso: string) => `${day(iso)}, ${new Date(iso).getFullYear()}`;

const short = (text: string) =>
  text.length <= QUOTE_LENGTH
    ? text
    : `${text.slice(0, QUOTE_LENGTH).replace(/\s+\S*$/, "")}...`;

function Row({ tick, children }: { tick: ReactNode; children: ReactNode }) {
  return (
    <div className="row">
      {tick}
      <div>{children}</div>
    </div>
  );
}

// the newest answers of each theme, and where there are enough, ones no theme before it has
function withQuotes(map: MapResponse): { theme: MapTheme; quotes: Moment[] }[] {
  const used = new Set<string>();
  return map.themes
    .filter((theme) => theme.recurring_since)
    .sort((a, b) => b.entry_ids.length - a.entry_ids.length)
    .slice(0, MOST_THEMES)
    .map((theme) => {
      const newest = map.moments
        .filter((moment) => theme.entry_ids.includes(moment.entry_id))
        .reverse();
      const fresh = newest.filter((moment) => !used.has(moment.entry_id));
      const picked = [...new Set([...fresh, ...newest])].slice(0, QUOTES);
      const quotes = map.moments.filter((moment) => picked.includes(moment));
      for (const moment of quotes) used.add(moment.entry_id);
      return { theme, quotes };
    });
}

function myMarks(theme: MapTheme): string {
  const marks = theme.entry_ids.map((id) => theme.marks[id]);
  const words = { helped: "it helped", hindered: "it got in the way", both: "both" };
  const said = Object.entries(words)
    .map(([mark, word]) => ({ word, times: marks.filter((other) => other === mark).length }))
    .filter(({ times }) => times > 0)
    .map(({ word, times }) => `${word} in ${times}`)
    .join(", ");
  return said && ` My marks: ${said}.`;
}
