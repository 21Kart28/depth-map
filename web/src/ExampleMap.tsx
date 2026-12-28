import { useState } from "react";
import type { MapAction, MapResponse, MapTheme } from "./api";
import { applyAction } from "./actions";
import { Board } from "./Board";
import sampleJson from "./sample.json";

const sample = sampleJson as unknown as MapResponse;
const DAYS_14 = 14 * 24 * 60 * 60 * 1000;

type Props = { own: MapResponse | null; onSummary: (sample: MapResponse) => void };

// a made-up person, with the visitor's own answers after theirs when own is given. What is done
// to it stays in the page and is gone on reload
export function ExampleMap({ own, onSummary }: Props) {
  const [done, setDone] = useState<MapAction[]>([]);
  const yours = new Set(own?.moments.map((moment) => moment.entry_id));

  function act(action: MapAction) {
    if (action.action !== "add") return setDone([...done, action]);
    // putting a theme back is undoing the step that took it off
    setDone(done.filter((past) => past.action !== "retire" || past.theme_id !== action.theme_id));
  }

  return (
    <Board
      map={done.reduce(applyAction, own ? withOwn(own) : sample)}
      madeUp
      yours={yours}
      onAction={act}
      // a page that says "made up" has none of the visitor's own answers on it
      onSummary={() => onSummary(done.reduce(applyAction, sample))}
    />
  );
}

function withOwn(own: MapResponse): MapResponse {
  const mine = new Map(own.emerging.map((theme) => [theme.id, theme]));
  const join = (theme: MapTheme) => {
    const extra = mine.get(theme.id);
    return extra ? joined(theme, extra, own) : theme;
  };
  const known = new Set([...sample.themes, ...sample.emerging].map((theme) => theme.id));
  return {
    ...sample,
    themes: sample.themes.map(join),
    emerging: [...sample.emerging.map(join), ...own.emerging.filter((theme) => !known.has(theme.id))],
    moments: [...sample.moments, ...own.moments],
  };
}

function joined(theme: MapTheme, extra: MapTheme, own: MapResponse): MapTheme {
  const first = own.moments.find((moment) => moment.entry_id === extra.entry_ids[0])!.created_at;
  // the page cannot tell a follow-up from a new answer, so all of the visitor's count as one here
  const comesBack =
    theme.entry_ids.length >= 2 && Date.parse(first) - Date.parse(theme.first_seen) >= DAYS_14;
  return {
    ...theme,
    label: extra.label,
    entry_ids: [...theme.entry_ids, ...extra.entry_ids],
    prompted_count: theme.prompted_count + extra.prompted_count,
    contradicting_entry_ids: [...theme.contradicting_entry_ids, ...extra.contradicting_entry_ids],
    marks: { ...theme.marks, ...extra.marks },
    recurring_since: theme.recurring_since ?? (comesBack ? first : null),
  };
}
