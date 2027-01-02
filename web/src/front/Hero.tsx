import { useEffect, useMemo, useState } from "react";
import type { ClientPage } from "../api";
import { answers as countOf, day } from "../kinds";
import { type Pair, sceneOf } from "../map/scene";
import { isStill, useFont, useMedia } from "../map/screen";
import { Sheet, keyOf } from "../map/Sheet";
import { placeWords, subjectOfPage } from "../map/subject";

// how long map.css takes to draw the map
const DRAWN = 2300;

// The map is drawn once when the page opens, and anything the visitor does ends that
function useDrawn(): boolean {
  const [isDrawn, setDrawn] = useState(() => !isStill());
  // the map waits for the typeface before it is drawn
  const isReady = useFont() > 0;
  useEffect(() => {
    const end = () => setDrawn(false);
    const timer = isReady ? setTimeout(end, DRAWN) : undefined;
    const signs = ["pointerdown", "keydown", "wheel", "scroll"];
    for (const sign of signs) window.addEventListener(sign, end, { passive: true });
    return () => {
      clearTimeout(timer);
      for (const sign of signs) window.removeEventListener(sign, end);
    };
  }, [isReady]);
  return isDrawn;
}

// the map of a made-up client, and under it her newest answer, or those of what is picked
export function Hero({ page }: { page: ClientPage }) {
  const isDrawn = useDrawn();
  const [picked, setPicked] = useState<string | null>(null);
  const [pair, setPair] = useState<Pair | null>(null);
  // how far back in the answers that are open
  const [back, setBack] = useState(0);
  const [lit, setLit] = useState<string | null>(null);

  // beside the text there is no room for the small names yet
  const isSmall = useMedia("(max-width: 81.99rem)");

  const subject = useMemo(() => subjectOfPage(page), [page]);
  const scene = useMemo(() => sceneOf(subject.map, subject.fresh), [subject]);
  const labelOf = (id: string) => scene.places.find((place) => place.id === id)!.label;
  const open = pair?.answers ?? scene.places.find((one) => one.id === picked)?.moments.map((moment) => moment.entry_id);
  const title = pair ? pair.ids.map(labelOf).join(" and ") : picked && labelOf(picked);
  const shown = open ? page.answers.find((one) => one.id === open.at(-1 - back))! : page.answers.at(-1)!;

  function pick(id: string, entryId?: string) {
    const ids = scene.places.find((one) => one.id === id)!.moments.map((moment) => moment.entry_id);
    const index = entryId ? ids.indexOf(entryId) : -1;
    setBack(index < 0 ? 0 : ids.length - 1 - index);
    setPicked(id === picked && !pair && index < 0 ? null : id);
    setPair(null);
  }

  function pickPair(one: Pair) {
    setBack(0);
    setPair(pair && keyOf(pair) === keyOf(one) ? null : one);
  }

  return (
    <div className="hero-map">
      <Sheet
        scene={scene}
        name={page.name}
        areas={subject.areas}
        fresh={subject.fresh}
        isSmall={isSmall}
        isDrawn={isDrawn}
        picked={picked}
        pair={pair && keyOf(pair)}
        lit={lit}
        onPick={pick}
        onPair={pickPair}
        onLight={setLit}
        describe={placeWords}
      />
      <div className="hero-words">
        <div aria-live="polite">
          <p className="when">
            {title && <strong>{title}</strong>}
            <span>
              {page.name}, {day(shown.created_at)}
            </span>
            {subject.fresh.has(shown.id) && <span className="fresh">new since the last session</span>}
          </p>
          <blockquote>{shown.text}</blockquote>
        </div>
        {open ? (
          <p className="hero-more">
            {pair ? `In the same answer ${open.length === 1 ? "once" : `${open.length} times`}` : countOf(open.length)}{" "}
            {open.length > 1 && (
              <button type="button" className="text" onClick={() => setBack((back + 1) % open.length)}>
                Next answer
              </button>
            )}
          </p>
        ) : (
          <p className="hero-more">
            Each circle is a theme and each dot an answer. Pick one to read the words.
          </p>
        )}
      </div>
    </div>
  );
}
