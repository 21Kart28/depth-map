import { type KeyboardEvent, type MouseEvent, useEffect, useMemo, useRef, useState } from "react";
import { columnsOf } from "./columns";
import { LINE, type Layout, NUMBER, PILL, type Name, type Spot, type Tie, dotsIn, groundOf, isFull, layoutOf, radiusOf, tiesOf } from "./layout";
import { isHit } from "./lines";
import { MarkShape } from "./Mark";
import { type Box, wrap } from "./names";
import type { Pair, Place, Scene } from "./scene";
import { measure, useFont, useWidth } from "./screen";

export type Arrangement = "themes" | "time" | "marks";

export const ARRANGEMENTS: { id: Arrangement; name: string }[] = [
  { id: "themes", name: "Themes" },
  { id: "time", name: "Over time" },
  { id: "marks", name: "Helped or got in the way" },
];

// map.css moves the circles in this time
const MOVE = 600;

export const keyOf = (pair: Pair) => pair.ids.join(" ");

export type SheetProps = {
  // all there is, which decides the places. With shown, only what had come up by then is drawn
  scene: Scene;
  shown?: Scene;
  arrangement?: Arrangement;
  // the person in the middle
  name: string;
  // the names of the parts of life, by id
  areas: Record<string, string>;
  // the answers that are new
  fresh: Set<string>;
  // upright, for a narrow screen
  isTall?: boolean;
  // names only for what came up again
  isSmall?: boolean;
  // drawn from the middle outwards when it comes onto the page
  isDrawn?: boolean;
  picked: string | null;
  pair?: string | null;
  // pointed at, here or in a list beside the map
  lit: string | null;
  // entryId when it was one of the theme's answers that was picked
  onPick?: (id: string, entryId?: string) => void;
  onPair?: (pair: Pair) => void;
  onLight?: (id: string | null) => void;
  describe: (place: Place) => string;
};

export function Sheet(props: SheetProps) {
  const frame = useRef<HTMLDivElement>(null);
  const room = useWidth(frame);
  const font = useFont();
  // in steps, so that a window that is pulled wider does not ask for a new map at every pixel
  const width = Math.floor((room || (props.isTall ? 352 : 1000)) / 16) * 16;
  return (
    <div className="map-sheet" ref={frame}>
      {room !== null && font > 0 && <Drawing {...props} width={width} font={font} />}
    </div>
  );
}

// The map in SVG, and over it real buttons, so that it works with the keyboard: one stop for the tab
// key, and the arrows go from theme to theme
function Drawing(props: SheetProps & { width: number; font: number }) {
  const { scene, shown = scene, arrangement = "themes", areas, fresh, width, font, isTall = false, isSmall = false } = props;
  const { isDrawn, picked, pair, lit, onPick, onPair, onLight, describe } = props;
  const inner = useRef<HTMLDivElement>(null);
  const isColumns = arrangement === "marks";
  const layout = useMemo(
    () => layoutOf({ scene, areas, width, isTall, isSmall, measure }),
    // names have other widths once the typeface is there
    [scene, areas, width, isTall, isSmall, font],
  );
  const columns = useMemo(() => (isColumns ? columnsOf(scene, width, isTall, measure) : null), [scene, width, isTall, isColumns, font]);
  const now = new Map(shown.places.map((place) => [place.id, place]));
  const spots = (columns ?? layout).spots.flatMap((spot) => {
    const place = now.get(spot.place.id);
    return place ? [asOf(spot, place, columns ? isTall : isTall || isSmall || isFull(scene), columns === null && isTall)] : [];
  });
  const height = (columns ?? layout).height;

  const isOnSheet = !isColumns && !isSmall && picked !== null;
  const links = isOnSheet ? shown.links.filter((link) => [link.source, link.target].includes(picked)) : [];
  const lines = useTies(layout, shown, isColumns ? null : picked, pair ?? null);
  const ties = lines.filter((tie) => tie.pair.answers.length > 0);
  const own = lines.flatMap((tie) => {
    const words = links.filter((link) => tie.pair.ids.includes(link.source) && tie.pair.ids.includes(link.target)).map(({ label }) => label);
    return words.length ? [{ tie, words }] : [];
  });
  const open = shown.pairs.find((one) => keyOf(one) === pair);
  // what stays as it is while the rest steps back
  const near = new Set<string>(
    open ? open.ids : picked ? [picked, ...ties.flatMap((tie) => tie.pair.ids), ...own.flatMap(({ tie }) => tie.pair.ids)] : [],
  );
  const isNear = (id: string) => near.size === 0 || near.has(id);
  const partIsNear = (part: string) => near.size === 0 || spots.some((spot) => spot.part === part && near.has(spot.place.id));

  const order = spots.map((spot) => spot.place.id);
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = order.indexOf((event.target as HTMLElement).dataset.place ?? "");
    if (index < 0) return;
    const last = order.length - 1;
    const to: Record<string, number> = {
      ArrowRight: index === last ? 0 : index + 1,
      ArrowLeft: index === 0 ? last : index - 1,
      Home: 0,
      End: last,
    };
    to.ArrowDown = to.ArrowRight;
    to.ArrowUp = to.ArrowLeft;
    if (!(event.key in to)) return;
    event.preventDefault();
    inner.current?.querySelector<HTMLElement>(`[data-place="${order[to[event.key]]}"]`)?.focus();
  }

  // a pick on a dot opens the answer it stands for
  function pick(event: MouseEvent, { place, x, y, r }: Spot) {
    const { left, top } = inner.current!.getBoundingClientRect();
    const dots = dotsIn(place.moments.length, r);
    const from = dots.at.map(([dx, dy]) => Math.hypot(event.clientX - left - x - dx, event.clientY - top - y - dy));
    const nearest = from.indexOf(Math.min(...from));
    onPick!(place.id, event.detail > 0 && from[nearest] < dots.size + 5 ? place.moments[nearest].entry_id : undefined);
  }

  // Only from one arrangement to the next do the circles travel. On any other change, as when the map
  // gets its width, they are where they belong at once
  const [settled, setSettled] = useState(arrangement);
  const isMoving = settled !== arrangement;
  useEffect(() => {
    if (!isMoving) return;
    const timer = setTimeout(() => setSettled(arrangement), MOVE + 300);
    return () => clearTimeout(timer);
  }, [arrangement, isMoving]);

  const stop = [lit, picked].find((id) => id && order.includes(id)) ?? order[0];
  return (
    <div
      className="map-inner"
      ref={inner}
      style={{ width, height }}
      data-moving={isMoving || undefined}
      data-drawn={isDrawn || undefined}
      onKeyDown={onKeyDown}
      onPointerLeave={() => onLight?.(null)}
    >
      <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} aria-hidden="true">
        {columns?.zones.map((zone, index) => (
          <g key={zone.title} className="map-zone">
            {index > 0 && <path d={isTall ? `M0 ${zone.y}H${width}` : `M${zone.x} 0V${height}`} />}
            <text x={isTall ? 0 : zone.x + zone.width / 2} y={zone.y + 26} textAnchor={isTall ? "start" : "middle"}>
              {zone.title}
            </text>
            {zone.isEmpty && (
              <text className="empty" x={isTall ? 0 : zone.x + zone.width / 2} y={zone.y + 50} textAnchor={isTall ? "start" : "middle"}>
                No theme
              </text>
            )}
          </g>
        ))}
        {!columns && (
          <>
            {layout.ring && (
              <ellipse className="map-ring" cx={layout.middle.x} cy={layout.middle.y} rx={layout.ring.rx} ry={layout.ring.ry} />
            )}
            <g className="map-branches">
              {layout.branches.map((branch, index) => (
                <path
                  key={index}
                  d={branch.path}
                  pathLength={1}
                  data-part={branch.part}
                  data-stem={branch.id === null || undefined}
                  data-near={branch.isNear || undefined}
                  data-gone={(branch.id !== null && !now.has(branch.id)) || undefined}
                  data-back={(branch.id ? !isNear(branch.id) : branch.part !== "" && !partIsNear(branch.part)) || undefined}
                />
              ))}
            </g>
            <g className="map-ties">
              {ties.map((tie) => (
                <TieLine
                  key={keyOf(tie.pair)}
                  tie={tie}
                  // on an earlier day a circle was smaller, and the line goes on under it
                  ends={shown === scene || layout.edge !== null ? [] : tie.pair.ids.map((id) => layout.spots.find((spot) => spot.place.id === id)!)}
                  isList={layout.edge !== null}
                  isOn={keyOf(tie.pair) === pair}
                  isBack={open !== undefined && keyOf(tie.pair) !== pair}
                  onPair={onPair}
                />
              ))}
            </g>
            {own.map(({ tie, words }) => (
              <OwnLink key={keyOf(tie.pair)} tie={tie} words={words} layout={layout} ties={ties} />
            ))}
            {layout.hubs.map((hub) => (
              <g key={hub.id} className="map-hub" data-part={hub.id} data-empty={hub.isEmpty || undefined} data-point={hub.lines.length === 0 || undefined} data-back={!partIsNear(hub.id) || undefined}>
                <rect className="ground" {...hub.box} rx={Math.min(12, hub.box.height / 2)} />
                <rect className="edge" {...hub.box} rx={Math.min(12, hub.box.height / 2)} />
                <text textAnchor="middle" fontSize={PILL.size}>
                  {hub.lines.map((text, index) => (
                    <tspan key={text} x={hub.x} y={hub.y + 4.5 + (index - (hub.lines.length - 1) / 2) * PILL.line}>
                      {text}
                    </tspan>
                  ))}
                </text>
              </g>
            ))}
            <g className="map-middle">
              <circle cx={layout.middle.x} cy={layout.middle.y} r={layout.middle.r} />
              <text x={layout.middle.x} y={layout.middle.y + 5} textAnchor="middle" fontSize={props.name.length > 6 ? 13 : 16}>
                {props.name}
              </text>
            </g>
          </>
        )}
        {spots.map((spot) => (
          <Theme
            key={spot.place.id}
            spot={spot}
            fresh={fresh}
            isBack={!isNear(spot.place.id)}
            isOn={spot.place.id === picked}
            isLit={spot.place.id === lit}
          />
        ))}
        {!isColumns && ties.map((tie) => tie.number && (
          <g key={keyOf(tie.pair)} className="map-number" data-on={keyOf(tie.pair) === pair || undefined} data-back={(open && keyOf(tie.pair) !== pair) || undefined}>
            <circle cx={tie.number[0]} cy={tie.number[1]} r={NUMBER} />
            <text x={tie.number[0]} y={tie.number[1] + 4.3} textAnchor="middle" fontSize={12}>
              {tie.pair.answers.length}
            </text>
          </g>
        ))}
        {spots.filter((spot) => spot.place.id === lit && !spot.name).map((spot) => (
          <Hint key={spot.place.id} spot={spot} width={width} />
        ))}
      </svg>
      {onPick &&
        spots.map((spot) => {
          const size = Math.max(44, 2 * spot.r + 4);
          return (
            <button
              key={spot.place.id}
              type="button"
              className="map-place map-moving"
              data-place={spot.place.id}
              aria-pressed={picked === spot.place.id}
              aria-label={describe(spot.place)}
              tabIndex={spot.place.id === stop ? 0 : -1}
              style={{ width: size, height: size, transform: `translate(${spot.x - size / 2}px, ${spot.y - size / 2}px)` }}
              onClick={(event) => pick(event, spot)}
              onPointerEnter={() => onLight?.(spot.place.id)}
              onFocus={() => onLight?.(spot.place.id)}
              onBlur={() => onLight?.(null)}
            />
          );
        })}
      {onPair && !isColumns && ties.map((tie) => tie.number && (
        <button
          key={keyOf(tie.pair)}
          type="button"
          className="map-pair"
          data-pair={keyOf(tie.pair)}
          // the list beside an open theme has the same pairs for the keyboard
          tabIndex={-1}
          aria-pressed={keyOf(tie.pair) === pair}
          aria-label={tie.pair.ids.map((id) => now.get(id)!.label).join(" and ") + `: in the same answer ${tie.pair.answers.length === 1 ? "once" : `${tie.pair.answers.length} times`}`}
          style={{ transform: `translate(${tie.number[0] - 14}px, ${tie.number[1] - 14}px)` }}
          onClick={() => onPair(tie.pair)}
        />
      ))}
    </div>
  );
}

// a theme as it was: the circle had fewer answers then, and its name was nearer
function asOf(spot: Spot, place: Place, isSmall: boolean, isList: boolean): Spot {
  if (place === spot.place) return spot;
  const r = radiusOf(place.moments.length, isSmall);
  const by = spot.r - r;
  const { name } = spot;
  if (!name || isList) return { ...spot, place, r };
  const box = { ...name.box };
  if (name.side === "left") box.x += by;
  if (name.side === "right") box.x -= by;
  if (name.side === "above") box.y += by;
  if (name.side === "below") box.y -= by;
  return { ...spot, place, r, name: { ...name, box } };
}

// at rest the pairs with the most answers, and with a theme picked all of its pairs
function useTies(layout: Layout, shown: Scene, picked: string | null, pair: string | null): Tie[] {
  return useMemo(() => {
    const now = new Map(shown.pairs.map((one) => [keyOf(one), one]));
    const rest = layout.ties.flatMap((tie) => {
      const was = now.get(keyOf(tie.pair));
      return was && was.answers.length > 1 ? [{ ...tie, pair: was }] : [];
    });
    if (pair && !picked) {
      if (rest.some((tie) => keyOf(tie.pair) === pair)) return rest;
      return [...rest, ...tiesOf(layout, [now.get(pair)].flatMap((one) => one ?? []))];
    }
    if (!picked) return rest;
    // a link of their own gets a line too, also where no answer has both themes
    const own = shown.links
      .filter((link) => [link.source, link.target].includes(picked))
      .map((link): Pair => ({ ids: [link.source, link.target].sort() as Pair["ids"], answers: [] }));
    const all = new Map([...own, ...shown.pairs.filter((one) => one.ids.includes(picked))].map((one) => [keyOf(one), one]));
    return tiesOf(layout, [...all.values()]);
  }, [layout, shown, picked, pair]);
}

// one width for every line: the number says how many, and a thick line reads as a strong cause
const WIDE = 2;

type TieProps = { tie: Tie; ends: Spot[]; isList: boolean; isOn: boolean; isBack: boolean; onPair?: (pair: Pair) => void };

function TieLine({ tie, ends, isList, isOn, isBack, onPair }: TieProps) {
  const path = ends.length ? `M${ends[0].x} ${ends[0].y}L${tie.path.slice(1)}L${ends[1].x} ${ends[1].y}` : tie.path;
  return (
    <g data-on={isOn || undefined} data-back={isBack || undefined}>
      {/* a thin gap where it runs over another line. In a list the lines of a theme leave it as one */}
      {!isList && <path className="under" d={path} strokeWidth={WIDE + 3} />}
      <path className="tie" d={path} strokeWidth={WIDE} pathLength={1} />
      {onPair && <path className="hit" d={tie.path} onClick={() => onPair(tie.pair)} />}
    </g>
  );
}

// a link the person drew, on the line between the two themes, in their own words where there is room
function OwnLink({ tie, words, layout, ties }: { tie: Tie; words: string[]; layout: Layout; ties: Tie[] }) {
  const ground = groundOf(layout);
  const lines = words.flatMap((text) => wrap(`“${text}”`, 130, (part) => measure(part, 13, 500)));
  const [wide, high] = [Math.max(...lines.map((text) => measure(text, 13, 500))) + 10, lines.length * 16 + 4];
  const numbers = ties.flatMap((one) => (one.number ? [{ x: one.number[0], y: one.number[1], r: NUMBER }] : []));
  const full = { rounds: [...ground.rounds, ...numbers], boxes: ground.boxes };
  const isFree = (box: Box) => {
    for (let x = box.x; x <= box.x + box.width; x += box.width / 8) {
      for (let y = box.y; y <= box.y + box.height; y += box.height / 3) if (isHit(x, y, full, 3)) return false;
    }
    return box.x > 2 && box.x + box.width < layout.width - 2 && box.y > 2 && box.y + box.height < layout.height - 2;
  };
  const spot = [0.5, 0.42, 0.58, 0.34, 0.66, 0.26, 0.74]
    .map((share) => tie.points[Math.round(share * (tie.points.length - 1))])
    .map(([x, y]): Box => ({ x: x - wide / 2, y: y - high / 2, width: wide, height: high }))
    .find(isFree);
  return (
    <g className="map-own">
      <path className="under" d={tie.path} />
      <path d={tie.path} />
      {spot && (
        <>
          <rect {...spot} />
          <text textAnchor="middle" fontSize={13}>
            {lines.map((text, index) => (
              <tspan key={index} x={spot.x + wide / 2} y={spot.y + 14 + index * 16}>
                {text}
              </tspan>
            ))}
          </text>
        </>
      )}
    </g>
  );
}

function Theme(props: { spot: Spot; fresh: Set<string>; isBack: boolean; isOn: boolean; isLit: boolean }) {
  const { spot, fresh, isBack, isOn, isLit } = props;
  const { place, x, y, r, name } = spot;
  const dots = dotsIn(place.moments.length, r);
  return (
    <g
      className="map-theme"
      data-part={spot.part}
      data-again={place.isRecurring || undefined}
      data-back={isBack || undefined}
      data-on={isOn || undefined}
      data-lit={isLit || undefined}
    >
      <g className="map-moving" style={{ transform: `translate(${x}px, ${y}px)` }}>
        <g className="map-grows">
          <circle className="ground" r={r} />
          <circle className="round" r={r} />
          {place.moments.map((moment, index) => (
            <g key={moment.entry_id} className="map-dot" transform={`translate(${dots.at[index][0].toFixed(1)} ${dots.at[index][1].toFixed(1)})`}>
              {fresh.has(moment.entry_id) && <circle className="map-new" r={dots.size * 1.9} strokeWidth={Math.max(1.2, dots.size * 0.5)} />}
              <MarkShape kind={place.marks[index]} size={dots.size} />
            </g>
          ))}
        </g>
      </g>
      {name && <NameText name={name} />}
    </g>
  );
}

function NameText({ name }: { name: Name }) {
  const { box, side, size, lines } = name;
  const anchor = side === "left" ? "end" : side === "right" ? "start" : "middle";
  const x = side === "left" ? box.x + box.width : side === "right" ? box.x : box.x + box.width / 2;
  return (
    <text className="map-name" textAnchor={anchor} fontSize={size}>
      {lines.map((text, index) => (
        <tspan key={index} x={x} y={box.y + size * LINE * (index + 0.8)}>
          {text}
        </tspan>
      ))}
    </text>
  );
}

// the name of a theme that a small map leaves out, while it is pointed at
function Hint({ spot, width }: { spot: Spot; width: number }) {
  const long = measure(spot.place.label, 13, 500) + 16;
  const x = Math.max(4, Math.min(width - long - 4, spot.x - long / 2));
  const y = spot.y - spot.r - 30 < 0 ? spot.y + spot.r + 6 : spot.y - spot.r - 30;
  return (
    <g className="map-hint">
      <rect x={x} y={y} width={long} height={24} rx={6} />
      <text x={x + long / 2} y={y + 16.5} textAnchor="middle" fontSize={13}>
        {spot.place.label}
      </text>
    </g>
  );
}
