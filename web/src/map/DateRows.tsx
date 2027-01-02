import type { MouseEvent } from "react";
import { day } from "../kinds";
import { MarkShape } from "./Mark";
import { type Place, inLists } from "./scene";
import type { Subject } from "./subject";

type Props = {
  places: Place[];
  subject: Subject;
  // the last session, where it lies between the answers
  since: string | null;
  picked: string | null;
  onPick: (id: string, entryId?: string) => void;
  describe: (place: Place) => string;
};

const noon = (iso: string) => Date.parse(iso.length === 10 ? `${iso}T23:59` : iso);

// the first of each month between two times, and the month the first one is in
function monthsOf(first: number, last: number): Date[] {
  const month = new Date(first);
  month.setDate(1);
  month.setHours(0, 0, 0, 0);
  const found: Date[] = [];
  for (; Number(month) <= last; month.setMonth(month.getMonth() + 1)) found.push(new Date(month));
  return found;
}

// one row for each theme, and in it each of its answers at its own date
export function DateRows({ places, subject, since, picked, onPick, describe }: Props) {
  const times = places.flatMap((place) => place.moments.map((moment) => noon(moment.created_at)));
  const [first, last] = [Math.min(...times), Math.max(...times)];
  const where = (time: number) => 2 + ((time - first) / Math.max(1, last - first)) * 96;
  const at = (time: number) => ({ left: `${where(time)}%` });
  const months = monthsOf(first, last);
  // no room for the name of a month that ends soon after the first answer
  const named = months.filter((_, index) => {
    const next = months[index + 1];
    return !next || where(Number(next)) - Math.max(0, where(Number(months[index]))) > 9;
  });
  const session = since && noon(since) < last ? noon(since) : null;

  // a pick near a mark opens the answer it stands for
  function pick(event: MouseEvent<HTMLButtonElement>, place: Place) {
    const marks = [...event.currentTarget.querySelectorAll<SVGElement>("svg")];
    const from = marks.map((mark) => {
      const { left, width } = mark.getBoundingClientRect();
      return Math.abs(event.clientX - left - width / 2);
    });
    const nearest = from.indexOf(Math.min(...from));
    onPick(place.id, event.detail > 0 && from[nearest] < 13 ? place.moments[nearest].entry_id : undefined);
  }

  return (
    <div className="map-dates">
      <div className="map-months" aria-hidden="true">
        {named.map((month) => (
          <span key={month.toISOString()} style={{ left: `${Math.max(0, where(Number(month)))}%` }}>
            {month.toLocaleDateString("en-US", { month: "long" })}
          </span>
        ))}
      </div>
      <div className="map-lines" aria-hidden="true">
        {months.slice(1).map((month) => (
          <i key={month.toISOString()} style={at(Number(month))} />
        ))}
        {session !== null && (
          <i className="session" style={at(session)}>
            <span>Last session, {day(since!)}</span>
          </i>
        )}
      </div>
      {inLists(places, subject).map((list) => (
        <ol key={list.title} aria-label={list.title}>
          {list.places.map((place) => (
            <li key={place.id}>
              <button
                type="button"
                data-place={place.id}
                aria-pressed={picked === place.id}
                aria-label={describe(place)}
                onClick={(event) => pick(event, place)}
              >
                <span>{place.label}</span>
                <span className="track">
                  {place.moments.map((moment, index) => (
                    <svg key={moment.entry_id} viewBox="-10 -10 20 20" aria-hidden="true" style={at(noon(moment.created_at))}>
                      {subject.fresh.has(moment.entry_id) && <circle className="map-new" r="7.6" strokeWidth="1.9" />}
                      <MarkShape kind={place.marks[index]} size={4.2} />
                    </svg>
                  ))}
                </span>
              </button>
            </li>
          ))}
        </ol>
      ))}
    </div>
  );
}
