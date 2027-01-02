import "./map.css";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { MapAction, MapResponse } from "../api";
import type { ClientPage } from "../api";
import { answers, day } from "../kinds";
import { DateRows } from "./DateRows";
import { Legend } from "./Legend";
import { isList, restOf } from "./layout";
import { PairPanel } from "./PairPanel";
import { type Pair, type Place, count, firstOn, inLists, lastOn, sceneOf } from "./scene";
import { useWidth } from "./screen";
import { ARRANGEMENTS, type Arrangement, Sheet, keyOf } from "./Sheet";
import { type Subject, placeWords, subjectOfMap, subjectOfPage } from "./subject";
import { ThemePanel } from "./ThemePanel";

// under this width the map stands upright
const NARROW = 700;
// a replay takes no longer than this, however many answers there are
const REPLAY = 8000;

type Props = {
  // the client's page for a therapist, or someone's own map
  page?: ClientPage;
  map?: MapResponse;
  // the theme that is open when the map comes onto the page
  start?: string | null;
  // without it the map can be read and not changed
  onAction?: (action: MapAction) => void;
};

export function useSubject(page?: ClientPage, map?: MapResponse): Subject {
  return useMemo(() => {
    if (page) return subjectOfPage(page);
    const areas = Object.fromEntries(map!.branches.map((branch) => [branch.id, branch.label]));
    return subjectOfMap(map!, areas);
  }, [page, map]);
}

// The whole map: the themes, ways to arrange them, and beside it the answers of the one that is open
export function PersonMap({ page, map, start = null, onAction }: Props) {
  const subject = useSubject(page, map);
  const box = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const side = useRef<HTMLElement>(null);
  const width = useWidth(box) || 1080;
  const isTall = width < NARROW;
  const [arrangement, setArrangement] = useState<Arrangement>("themes");
  const [picked, setPicked] = useState<string | null>(start);
  // two themes whose line was picked
  const [pair, setPair] = useState<string | null>(null);
  const [entry, setEntry] = useState<string | null>(null);
  const [lit, setLit] = useState<string | null>(null);
  const [isBefore, setBefore] = useState(false);
  // how many answers a replay has come to
  const [step, setStep] = useState<number | null>(null);

  const all = subject.map.moments;
  const { fresh, since } = subject;
  const moments = useMemo(() => {
    if (step !== null) return all.slice(0, step);
    return isBefore ? all.filter((moment) => !fresh.has(moment.entry_id)) : all;
  }, [all, step, isBefore, fresh]);
  // the places are those of today, also while the map shows an earlier day
  const whole = useMemo(() => sceneOf(subject.map, fresh), [subject, fresh]);
  const scene = useMemo(
    () => (moments === all ? whole : sceneOf(subject.map, fresh, moments)),
    [subject, fresh, moments, all, whole],
  );
  const place = scene.places.find((other) => other.id === picked) ?? null;
  const both = scene.pairs.find((other) => keyOf(other) === pair) ?? null;
  const isOpen = place !== null || both !== null;

  const pace = Math.max(130, Math.min(480, REPLAY / all.length));
  useEffect(() => {
    if (step === null) return;
    const timer = setTimeout(() => setStep(step < all.length ? step + 1 : null), step < all.length ? pace : 900);
    return () => clearTimeout(timer);
  }, [step, all.length, pace]);

  function pick(id: string, entryId?: string) {
    if (id === picked && !entryId && !pair) return close();
    flushSync(() => {
      setPicked(id);
      setPair(null);
      setEntry(entryId ?? null);
      setStep(null);
    });
    heading.current?.focus({ preventScroll: true });
    // on a small screen the panel lies over the lower half
    box.current?.querySelector(`[data-place="${id}"]`)?.scrollIntoView({ block: "nearest" });
  }

  // a line opens the answers that have both themes. From an open theme, closing them leads back to it
  function pickPair(one: Pair) {
    if (keyOf(one) === pair) return close();
    flushSync(() => {
      setPair(keyOf(one));
      setStep(null);
    });
    heading.current?.focus({ preventScroll: true });
  }

  function close() {
    const last = pair ? `[data-pair="${pair}"]` : `[data-place="${picked}"]`;
    flushSync(() => (pair ? setPair(null) : setPicked(null)));
    if (pair && picked) return heading.current?.focus({ preventScroll: true });
    box.current?.querySelector<HTMLElement>(last)?.focus({ preventScroll: true });
  }

  function act(action: MapAction) {
    flushSync(() => {
      if (action.action === "retire") setPicked(null);
      onAction?.(action);
    });
    // these take away the button that was used, and the focus with it
    if (action.action !== "mark" && action.action !== "link") {
      (heading.current ?? box.current)?.focus({ preventScroll: true });
    }
  }

  // what opens starts at its top, also where the last one was read further down
  useLayoutEffect(() => {
    if (side.current) side.current.scrollTop = 0;
  }, [picked, pair]);

  const isSheet = arrangement !== "time";
  const rest = restOf(whole.pairs);
  return (
    <div
      className="person-map"
      ref={box}
      tabIndex={-1}
      data-open={isOpen ? "" : undefined}
      onKeyDown={(event) => event.key === "Escape" && isOpen && close()}
    >
      <div className="map-tools">
        <div className="switch" role="group" aria-label="Arrange by">
          {ARRANGEMENTS.map(({ id, name }) => (
            <button
              key={id}
              type="button"
              aria-pressed={arrangement === id}
              onClick={() => {
                setArrangement(id);
                setPair(null);
              }}
            >
              {name}
            </button>
          ))}
        </div>
        {since && fresh.size > 0 && fresh.size < all.length && (
          <div className="switch" role="group" aria-label="As of">
            {[false, true].map((isPast) => (
              <button
                key={String(isPast)}
                type="button"
                aria-pressed={isBefore === isPast}
                onClick={() => {
                  setStep(null);
                  setBefore(isPast);
                }}
              >
                {isPast ? `At last session, ${day(since)}` : "Now"}
              </button>
            ))}
          </div>
        )}
        {all.length > 3 && (
          <button
            type="button"
            className="outlined small"
            onClick={() => {
              setBefore(false);
              setPicked(null);
              setPair(null);
              setStep(step === null ? 1 : null);
            }}
          >
            {step === null ? "Replay" : "Stop"}
          </button>
        )}
        <p className="note map-when" role={step === null ? "status" : undefined}>
          {step !== null && moments.length > 0 && `${day(moments.at(-1)!.created_at)}, ${answers(moments.length)}`}
          {step === null && isBefore && `${answers(moments.length)}. Each theme stays where it is today.`}
        </p>
      </div>

      <div className="map-main">
        {isSheet ? (
          <Sheet
            scene={whole}
            shown={scene}
            arrangement={arrangement}
            name={subject.name ?? "You"}
            areas={subject.areas}
            fresh={fresh}
            isTall={isTall}
            picked={place?.id ?? null}
            pair={both && keyOf(both)}
            lit={lit}
            onPick={pick}
            onPair={pickPair}
            onLight={setLit}
            describe={placeWords}
          />
        ) : isTall ? (
          // on a narrow screen there is no room for a field beside the names
          <ByDate scene={scene.places} picked={picked} onPick={pick} />
        ) : (
          <DateRows places={scene.places} subject={subject} since={since} picked={picked} onPick={pick} describe={placeWords} />
        )}
        <Legend
          since={fresh.size > 0 && !isBefore ? since : null}
          name={subject.name}
          arrangement={arrangement}
          isList={isList(whole, isTall)}
          least={rest.pairs.length ? rest.least : null}
        />
      </div>

      {(isOpen || isSheet) && <aside ref={side} className="map-side" aria-label={both ? "Two themes together" : place ? place.label : "Themes"}>
        {both ? (
          <PairPanel key={pair} subject={subject} scene={scene} pair={both} heading={heading} onPick={pick} onClose={close} />
        ) : place ? (
          // the key makes it a new panel, scrolled to its top, for each theme
          <ThemePanel
            key={place.id}
            subject={subject}
            scene={scene}
            place={place}
            entry={entry}
            heading={heading}
            onPick={pick}
            onPair={pickPair}
            onClose={close}
            onAction={onAction && act}
          />
        ) : (
          <Index places={scene.places} subject={subject} onPick={pick} onLight={setLit} />
        )}
      </aside>}

      <details className="map-table">
        <summary>Read the map as a table</summary>
        <div>
          <Table places={scene.places} subject={subject} />
        </div>
      </details>
    </div>
  );
}

type IndexProps = {
  places: Place[];
  subject: Subject;
  onPick: (id: string) => void;
  onLight: (id: string | null) => void;
};

// what is on the map, in words. Pointing at a line lights its circle
function Index({ places, subject, onPick, onLight }: IndexProps) {
  const lists = inLists(places, subject);
  return (
    <>
      {!places.some((place) => place.isRecurring) && (
        <p className="note">Nothing recurring yet. That takes 3 answers over at least 14 days.</p>
      )}
      {lists.map(({ title, places }, index) => (
        <section key={title}>
          <h2>
            {title} {index === 0 && <span className="note">answers</span>}
          </h2>
          <ul className={places[0].isRecurring ? undefined : "map-rest"}>
            {places.map((place) => (
              <li key={place.id}>
                <button
                  type="button"
                  className="map-row"
                  onClick={() => onPick(place.id)}
                  onPointerEnter={() => onLight(place.id)}
                  onPointerLeave={() => onLight(null)}
                  onFocus={() => onLight(place.id)}
                  onBlur={() => onLight(null)}
                >
                  <span>{place.label}</span>
                  <span className="note">{place.moments.length}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}

// on a narrow screen the themes would lie over each other along the dates
function ByDate(props: { scene: Place[]; picked: string | null; onPick: (id: string) => void }) {
  const places = [...props.scene].sort((a, b) => lastOn(b).localeCompare(lastOn(a)));
  return (
    <ol className="map-list">
      {places.map((place) => (
        <li key={place.id}>
          <button type="button" className="map-row" aria-pressed={props.picked === place.id} onClick={() => props.onPick(place.id)}>
            <time dateTime={lastOn(place)}>{day(lastOn(place))}</time>
            <span>{place.label}</span>
            <span className="note">{place.moments.length}</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

function Table({ places, subject }: { places: Place[]; subject: Subject }) {
  const hasClinical = places.some((place) => subject.clinical(place.id));
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">Theme</th>
          {hasClinical && <th scope="col">Clinical name</th>}
          <th scope="col">Area</th>
          <th scope="col">Answers</th>
          <th scope="col">Came up again</th>
          {subject.fresh.size > 0 && <th scope="col">New</th>}
          <th scope="col">Asked about</th>
          <th scope="col">Helped</th>
          <th scope="col">Got in the way</th>
          <th scope="col">First</th>
          <th scope="col">Last</th>
        </tr>
      </thead>
      <tbody>
        {places.map((place) => (
          <tr key={place.id}>
            <th scope="row">{place.label}</th>
            {hasClinical && <td>{subject.clinical(place.id)}</td>}
            <td>{place.area ? subject.areas[place.area] : "Added by hand"}</td>
            <td>{place.moments.length}</td>
            <td>{place.isRecurring ? "Yes" : "No"}</td>
            {subject.fresh.size > 0 && <td>{place.fresh}</td>}
            <td>{subject.asked(place)}</td>
            <td>{count(place, "helped")}</td>
            <td>{count(place, "hindered")}</td>
            <td>{day(firstOn(place))}</td>
            <td>{day(lastOn(place))}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
