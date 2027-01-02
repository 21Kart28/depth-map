import { ADDED, type Branch, type Hub, LINE, type Layout, NUMBER, type Needs, PARTS, PILL, type Spot, type Tie, radiusOf } from "./layout";
import type { Line } from "./lines";
import { type Point, wrap } from "./names";
import type { Pair } from "./scene";

// The map for a narrow screen. The person is at the top and the parts of life follow one under the
// other, always in the same order. What came up again is near the line on the left, and what came up
// once or twice is further from it

const TRUNK = 30;
// where the branches of a part go down, and the middle of each kind of circle
const STEM = 48;
const NEAR = 100;
const FAR = 138;

export function uprightOf({ scene, areas, width: room, measure }: Needs): Layout {
  const width = Math.min(room, 560);
  // on the right there is room for the lines between themes
  const edge = width - (scene.pairs.length ? 58 : 4);
  const middle = { x: TRUNK, y: 32, r: 30 };
  const hubs: Hub[] = [];
  const spots: Spot[] = [];
  const branches: Branch[] = [];
  let y = 84;
  let before = middle.y;
  for (const id of [...PARTS.map(([id]) => id), ADDED]) {
    const own = scene.places
      .filter((place) => (place.area ?? ADDED) === id)
      .sort((a, b) => Number(b.isRecurring) - Number(a.isRecurring) || b.moments.length - a.moments.length);
    if (!own.length && !areas[id]) continue;
    const name = areas[id] ?? "Added by hand";
    const wide = Math.ceil(measure(name, PILL.size, PILL.weight)) + 20;
    const box = { x: TRUNK - 12, y, width: wide, height: PILL.height };
    const hub = { id, lines: [name], box, x: box.x + wide / 2, y: y + PILL.height / 2, isEmpty: !own.length };
    hubs.push(hub);
    branches.push({ ...line([[TRUNK, before], [TRUNK, hub.y]]), part: "", id: null, isNear: true });
    before = hub.y;
    y += PILL.height + 8;
    for (const place of own) {
      const r = radiusOf(place.moments.length, true);
      const size = place.isRecurring ? 15 : 14;
      const weight = place.isRecurring ? 600 : 450;
      const x = place.isRecurring ? NEAR : FAR;
      const left = place.isRecurring ? NEAR + 46 : FAR + 30;
      const lines = wrap(place.label, edge - 10 - left, (text) => measure(text, size, weight));
      const long = Math.ceil(Math.max(...lines.map((text) => measure(text, size, weight)))) + 2;
      const high = Math.ceil(lines.length * size * LINE);
      const tall = Math.max(2 * r, high, 30);
      const middleOf = y + tall / 2;
      spots.push({
        place,
        part: id,
        x,
        y: middleOf,
        r,
        name: { lines, size, side: "right", box: { x: left, y: middleOf - high / 2, width: long, height: high } },
      });
      branches.push({
        ...line([[STEM, hub.y], [STEM, middleOf], [x, middleOf]]),
        part: id,
        id: place.id,
        isNear: place.isRecurring,
      });
      y += tall + 10;
    }
    y += own.length ? 12 : 8;
  }
  return { edge, width, height: Math.ceil(y), middle, ring: null, hubs, spots, branches, ties: [] };
}

// through these points, with round corners
function line(points: Point[]): Line {
  let path = `M${points[0]}`;
  points.slice(1).forEach(([x, y], index) => {
    const next = points[index + 2];
    if (!next) return void (path += `L${x} ${y}`);
    const [from, by] = [points[index], 10];
    const back: Point = [x - Math.sign(x - from[0]) * by, y - Math.sign(y - from[1]) * by];
    const on: Point = [x + Math.sign(next[0] - x) * by, y + Math.sign(next[1] - y) * by];
    path += `L${back}Q${x} ${y} ${on}`;
  });
  return { path, points, isClear: true };
}

// The lines between themes, beside the names: out of one row, down, and into the other. Each has a way
// down of its own, the longest the furthest out
export function bracketsOf(layout: Layout, edge: number, pairs: Pair[]): Tie[] {
  const spotOf = new Map(layout.spots.map((spot) => [spot.place.id, spot]));
  const rows = pairs
    .map((pair) => {
      const [a, b] = pair.ids.map((id) => spotOf.get(id)!).sort((a, b) => a.y - b.y);
      return { pair, a, b, lane: 0 };
    })
    .sort((a, b) => a.b.y - a.a.y - (b.b.y - b.a.y));
  for (const row of rows) {
    const taken = new Set(
      rows.slice(0, rows.indexOf(row)).filter((other) => other.a.y <= row.b.y && other.b.y >= row.a.y).map(({ lane }) => lane),
    );
    while (taken.has(row.lane)) row.lane++;
  }
  const lanes = Math.max(0, ...rows.map(({ lane }) => lane)) + 1;
  const numbers: Point[] = [];
  return rows.map(({ pair, a, b, lane }): Tie => {
    const x = edge + 12 + (lane + 0.5) * ((layout.width - edge - 14) / lanes);
    const ends = [a, b].map(({ name }): number => name!.box.x + name!.box.width + 8);
    const [top, bottom] = [a.y, b.y];
    const isFree = (y: number) => numbers.every(([otherX, otherY]) => Math.hypot(x - otherX, y - otherY) > 2 * NUMBER + 2);
    const y = [0.5, 0.35, 0.65, 0.22, 0.78].map((share) => top + (bottom - top) * share).find(isFree) ?? (top + bottom) / 2;
    numbers.push([x, y]);
    return { ...line([[ends[0], top], [x, top], [x, bottom], [ends[1], bottom]]), pair, number: [x, y] };
  });
}
