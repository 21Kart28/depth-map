import { CLEAR, type Line, type Round, route, spotOn } from "./lines";
import { bracketsOf, uprightOf } from "./upright";
import { type Box, type Measure, type Point, overlap, wrap } from "./names";
import type { Pair, Place, Scene } from "./scene";

// Where everything on the map is. The person is in the middle and the parts of life are around them,
// each always in the same direction. A theme hangs on its part: near the middle when it came up
// again, further out when it came up once or twice. Nothing here knows about the page, and the same
// answers always give the same map

// the parts of life, clockwise from the top, and their direction in degrees
export const PARTS: [id: string, direction: number][] = [
  ["self", -101],
  ["people", -42],
  ["daily-life", 6],
  ["actions", 56],
  ["body", 110],
  ["feelings", 148],
  ["matters", 184],
  ["thoughts", 223],
];
// for themes that were added by hand and belong to no part
export const ADDED = "added";

export type Side = "above" | "below" | "left" | "right";
export type Name = { lines: string[]; size: number; side: Side; box: Box };
export type Spot = Round & { place: Place; part: string; name: Name | null };
export type Hub = { id: string; lines: string[]; box: Box; x: number; y: number; isEmpty: boolean };
export type Tie = Line & { pair: Pair; number: Point | null };
export type Branch = Line & { part: string; id: string | null; isNear: boolean };
export type Layout = {
  // where the names of an upright map end, and the lines beside them begin
  edge: number | null;
  width: number;
  height: number;
  middle: Round;
  // what is inside came up again
  ring: { rx: number; ry: number } | null;
  hubs: Hub[];
  spots: Spot[];
  branches: Branch[];
  // the pairs that are drawn while no theme is picked
  ties: Tie[];
};

export type Needs = {
  scene: Scene;
  // the names of the parts, by id
  areas: Record<string, string>;
  width: number;
  isTall: boolean;
  // a small map names only what came up again
  isSmall: boolean;
  measure: Measure;
};

export const LINE = 1.2;
export const PILL = { size: 13, weight: 500, height: 24, line: 15 };

// the area of a circle follows its answers, up to a limit
export const radiusOf = (answers: number, isSmall = false) =>
  Math.min(isSmall ? 36 : 56, (isSmall ? 4 : 5) + (isSmall ? 9.5 : 14) * Math.sqrt(answers));

// One dot for each answer, the oldest first: on a circle while there are few, then from the middle out
export function dotsIn(answers: number, r: number): { at: Point[]; size: number } {
  const on = (count: number, far: number): Point[] =>
    Array.from({ length: count }, (_, index) => {
      const turn = (index / count) * 2 * Math.PI - Math.PI / 2;
      return [Math.cos(turn) * far, Math.sin(turn) * far];
    });
  if (answers === 1) return { at: [[0, 0]], size: Math.min(3.9, r * 0.24) };
  if (answers <= 6) return { at: on(answers, r * (answers === 2 ? 0.42 : 0.52)), size: Math.min(3.9, r * 0.17) };
  if (answers <= 9) return { at: [[0, 0], ...on(answers - 1, r * 0.64)], size: Math.min(3.9, r * 0.11) };
  const apart = (r * 1.32) / Math.sqrt(answers);
  return {
    at: Array.from({ length: answers }, (_, index): Point => {
      const far = Math.sqrt((index + 0.5) / answers) * r * 0.86;
      return [Math.cos(index * 2.39996) * far, Math.sin(index * 2.39996) * far];
    }),
    size: Math.min(3.9, apart * 0.27),
  };
}

// the pairs a map at rest shows. With many of them only those that came up together most
export function restOf(pairs: Pair[], most = 8): { least: number; pairs: Pair[] } {
  let least = 2;
  while (pairs.filter((pair) => pair.answers.length >= least).length > most) least++;
  return { least, pairs: pairs.filter((pair) => pair.answers.length >= least) };
}

const boxOf = ({ x, y, r }: Round, wide: number, high: number, side: Side): Box => {
  if (side === "left") return { x: x - r - 7 - wide, y: y - high / 2, width: wide, height: high };
  if (side === "right") return { x: x + r + 7, y: y - high / 2, width: wide, height: high };
  return { x: x - wide / 2, y: side === "above" ? y - r - 5 - high : y + r + 5, width: wide, height: high };
};

// so many themes that their circles are as small as on a small map
export const isFull = (scene: Scene) => scene.places.length > 16;

const radiusOfMiddle = (isSmall: boolean) => (isSmall ? 27 : 34);

const rad = (degrees: number) => (degrees * Math.PI) / 180;

function hubsOf({ scene, areas, width, isSmall, measure }: Needs, height: number): Hub[] {
  const [rx, ry] = isSmall ? [58, 52] : width < 900 ? [114, 82] : [134, 88];
  const limit = width < 900 ? 100 : 170;
  // on a high map the parts are further apart, with room for lines and themes between them
  const spread = Math.max(1, height / (isSmall ? 360 : 560));
  const used = new Set(scene.places.map((place) => place.area ?? ADDED));
  const parts = PARTS.filter(([id]) => areas[id]);
  if (used.has(ADDED)) parts.push([ADDED, 84]);
  const hubs = parts.map(([id, direction]): Hub => {
    // on a small map a part is a point without its name
    const lines = isSmall ? [] : wrap(id === ADDED ? "Added by hand" : areas[id], limit, (text) => measure(text, PILL.size, PILL.weight));
    const wide = isSmall ? 8 : Math.ceil(Math.max(...lines.map((text) => measure(text, PILL.size, PILL.weight)))) + 20;
    const high = isSmall ? 8 : PILL.height + (lines.length - 1) * PILL.line;
    const far = id === ADDED ? 1.5 : 1;
    const [x, y] = [Math.cos(rad(direction)) * rx, Math.sin(rad(direction)) * ry * far * spread];
    return { id, lines, x, y, isEmpty: !used.has(id), box: { x: x - wide / 2, y: y - high / 2, width: wide, height: high } };
  });
  // the names of the parts are of different lengths, and give way to each other and to the middle
  const middle = squareOf({ x: 0, y: 0, r: radiusOfMiddle(isSmall) + 8 });
  const move = (hub: Hub, x: number, y: number) => {
    hub.x += x;
    hub.y += y;
    hub.box = { ...hub.box, x: hub.box.x + x, y: hub.box.y + y };
  };
  for (let round = 0; round < 60; round++) {
    hubs.forEach((a, index) => {
      if (overlap(a.box, middle)) move(a, Math.abs(a.y) < 40 ? Math.sign(a.x) * 2 : 0, Math.abs(a.y) < 40 ? 0 : Math.sign(a.y) * 2);
      for (const b of hubs.slice(index + 1)) {
        if (!overlap(a.box, b.box, 9)) continue;
        const way = Math.sign(a.y - b.y) || 1;
        move(a, 0, way);
        move(b, 0, -way);
      }
    });
  }
  return hubs;
}

// how near two themes may stand, and how near they would rather not
const near = (isSmall: boolean) => (isSmall ? { apart: 9, airy: 24, clear: 3 } : { apart: 13, airy: 36, clear: CLEAR });

const squareOf = ({ x, y, r }: Round): Box => ({ x: x - r, y: y - r, width: 2 * r, height: 2 * r });

// the box around all of these
function around(boxes: Box[]): Box {
  const [x, y] = [Math.min(...boxes.map((box) => box.x)), Math.min(...boxes.map((box) => box.y))];
  return {
    x,
    y,
    width: Math.max(...boxes.map((box) => box.x + box.width)) - x,
    height: Math.max(...boxes.map((box) => box.y + box.height)) - y,
  };
}

// how far two boxes are from each other, less than nothing when they touch
const gapOf = (a: Box, b: Box) =>
  Math.max(a.x - b.x - b.width, b.x - a.x - a.width, a.y - b.y - b.height, b.y - a.y - a.height);

// whether a straight line comes nearer to a box than that
function runsInto([ax, ay]: Point, [bx, by]: Point, box: Box, room: number): boolean {
  const left = box.x - room;
  const right = box.x + box.width + room;
  const top = box.y - room;
  const bottom = box.y + box.height + room;
  if ((ax < left && bx < left) || (ax > right && bx > right) || (ay < top && by < top) || (ay > bottom && by > bottom)) return false;
  // it does unless all four corners are on one side of it
  const side = (x: number, y: number) => (bx - ax) * (y - ay) - (by - ay) * (x - ax) > 0;
  const first = side(left, top);
  return first !== side(right, top) || first !== side(left, bottom) || first !== side(right, bottom);
}

function distance(point: Point, a: Point, b: Point): number {
  const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
  const along = Math.max(0, Math.min(1, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(point[0] - a[0] - dx * along, point[1] - a[1] - dy * along);
}

// reach: all of it, with its branch
type Choice = { x: number; y: number; side: Side; boxes: Box[]; reach: Box; cost: number };
type Theme = { place: Place; hub: Hub; r: number; names: Map<Side, Name | null>; ties: { id: string; weight: number }[] };

function themesOf({ scene, isSmall, measure }: Needs, hubs: Hub[]): Theme[] {
  const rest = restOf(scene.pairs).pairs;
  return scene.places.map((place): Theme => {
    const r = radiusOf(place.moments.length, isSmall || isFull(scene));
    const size = place.isRecurring ? (isSmall ? 13 : isFull(scene) ? 14 : 15) : 13;
    const weight = place.isRecurring ? 600 : 450;
    const nameOn = (side: Side): Name | null => {
      if (isSmall && !place.isRecurring) return null;
      const limit = isSmall ? 100 : side === "left" || side === "right" ? 124 : 130;
      const lines = wrap(place.label, limit, (text) => measure(text, size, weight));
      const wide = Math.ceil(Math.max(...lines.map((text) => measure(text, size, weight)))) + 2;
      return { lines, size, side, box: boxOf({ x: 0, y: 0, r }, wide, Math.ceil(lines.length * size * LINE), side) };
    };
    const sides: Side[] = isSmall && !place.isRecurring ? ["below"] : ["below", "above", "right", "left"];
    return {
      place,
      hub: hubs.find((hub) => hub.id === (place.area ?? ADDED)) ?? hubs[0],
      r,
      names: new Map(sides.map((side) => [side, nameOn(side)])),
      ties: rest.flatMap(({ ids, answers }) =>
        ids.includes(place.id) ? [{ id: ids[ids[0] === place.id ? 1 : 0], weight: Math.min(4, answers.length) }] : [],
      ),
    };
  });
}

// Finds a place for every theme on a sheet of one height, if it is high enough. Each gets the
// best place the others leave, and then all look again a few times, as the others have moved. When the
// sheet is too low it says how many things still touch.
// Everything is measured from the middle
function settle(needs: Needs, hubs: Hub[], themes: Theme[], height: number): { spots: Spot[]; ring: Point } | number {
  const { width, isSmall } = needs;
  const { apart, airy, clear } = near(isSmall);
  const [halfX, halfY] = [width / 2 - 4, height / 2 - 4];
  // the room outside of the ring, less of it where few themes came up once or twice
  const far = themes.filter(({ place }) => !place.isRecurring).length;
  const share = Math.min(1, (far / themes.length) * 1.6);
  const outside: Point = isSmall ? [38, 34] : [Math.min(170, width * 0.17), 50];
  let ring: Point = [halfX - 8 - (outside[0] - 8) * share, halfY - 8 - (outside[1] - 8) * share];
  const middle = squareOf({ x: 0, y: 0, r: radiusOfMiddle(isSmall) + 4 });
  const fixed = [middle, ...hubs.map((hub) => hub.box)];
  const done = new Map<string, { spot: Spot; hub: Hub; boxes: Box[]; reach: Box }>();

  const grid: Point[] = [];
  const step = isSmall ? 14 : Math.max(22, Math.min(28, Math.sqrt((width * height) / 1500)));
  for (let y = -Math.floor(halfY / step) * step; y <= halfY; y += step) {
    for (let x = -Math.floor(halfX / step) * step; x <= halfX; x += step) grid.push([x, y]);
  }

  // what speaks against a place, whatever themes are around it. Infinity where it cannot be
  function costAt({ place, hub, r }: Theme, x: number, y: number): number {
    const far = Math.hypot(x, y);
    if (far < 1) return Infinity;
    const edge = (by: number) => Math.hypot((x * (1 + by / far)) / ring[0], (y * (1 + by / far)) / ring[1]);
    if (place.isRecurring ? edge(r * 0.9) > 1 : edge(-r) < 1.03) return Infinity;
    const long = Math.hypot(x - hub.x, y - hub.y);
    const turn = Math.atan2(y * 1.2, x) - Math.atan2(hub.y * 1.2, hub.x);
    const off = Math.abs(Math.atan2(Math.sin(turn), Math.cos(turn)));
    if (off > 2) return Infinity;
    return long * (place.isRecurring ? 0.9 : 0.5) + off * off * 90;
  }

  // the places a theme can have, the best first
  function choicesOf(theme: Theme, points: Point[]): Choice[] {
    const { hub, r, names } = theme;
    const from: Point = [hub.x, hub.y];
    const choices: Choice[] = [];
    for (const [x, y] of points) {
      const cost = costAt(theme, x, y);
      if (cost === Infinity) continue;
      if (fixed.some((other) => other !== hub.box && runsInto(from, [x, y], other, clear))) continue;
      const own = squareOf({ x, y, r });
      if (isOut(own)) continue;
      for (const [side, name] of names) {
        if (isInward(side, x)) continue;
        const boxes = name ? [own, shifted(name.box, x, y)] : [own];
        if (name && (isOut(boxes[1]) || runsInto(from, [x, y], boxes[1], 3))) continue;
        const reach = around([...boxes, { x: hub.x, y: hub.y, width: 0, height: 0 }]);
        choices.push({ x, y, side, boxes, reach, cost: cost + (name ? costOfSide(side, x, y, theme.place.isRecurring, halfX) : 0) });
      }
    }
    return choices.sort((a, b) => a.cost - b.cost);
  }
  const isOut = (box: Box) =>
    box.x < -halfX || box.x + box.width > halfX || box.y < -halfY || box.y + box.height > halfY ||
    fixed.some((other) => gapOf(box, other) < apart);

  // What speaks against it with the others around. Every thing that touches another costs a fine,
  // which goes up from round to round: so a theme that is in the way finds another place. Null when it
  // is more than the least so far
  let fine = 120;
  function among(theme: Theme, { x, y, boxes, reach, cost: own }: Choice, least: number): { cost: number; faults: number } | null {
    const { r, hub, ties } = theme;
    const from: Point = [hub.x, hub.y];
    const to: Point = [x, y];
    let cost = own;
    let faults = 0;
    for (const [id, other] of done) {
      if (id === theme.place.id) continue;
      if (cost + faults * fine >= least) return null;
      const tie = ties.find((one) => one.id === id);
      if (!tie && gapOf(reach, other.reach) > airy) continue;
      const [start, end]: Point[] = [[other.hub.x, other.hub.y], [other.spot.x, other.spot.y]];
      let gap = airy;
      for (const box of boxes) for (const one of other.boxes) gap = Math.min(gap, gapOf(box, one));
      cost += (airy - gap) * 0.9;
      if (gap < apart) faults++;
      if (cost + faults * fine >= least) return null;
      if (distance(end, from, to) < other.spot.r + clear + 2 || distance(to, start, end) < r + clear + 2) faults++;
      if (other.boxes[1] && runsInto(from, to, other.boxes[1], clear)) faults++;
      if (boxes[1] && runsInto(start, end, boxes[1], clear)) faults++;
      if (hub !== other.hub && isCrossing(from, to, start, end)) faults++;
      if (!tie) continue;
      // a line with a number needs room for it, and is best short and straight
      const long = Math.hypot(x - end[0], y - end[1]);
      if (long - r - other.spot.r < 40) faults++;
      cost += long * 0.1 * tie.weight;
      for (const box of fixed) if (runsInto(to, end, box, clear)) cost += 26;
      for (const [third, one] of done) {
        if (third !== id && third !== theme.place.id && one.boxes.some((box) => runsInto(to, end, box, clear))) cost += 26;
      }
    }
    return { cost: cost + faults * fine, faults };
  }

  function best(theme: Theme, choices: Choice[]) {
    let found: (Choice & { faults: number }) | null = null;
    for (const choice of choices) {
      if (found && found.cost <= choice.cost) break;
      const more = among(theme, choice, found?.cost ?? Infinity);
      if (more && (!found || more.cost < found.cost)) found = { ...choice, ...more };
    }
    return found;
  }

  // how many things touch the theme at its new place, or null when there is none at all
  function put(theme: Theme, choices: Choice[]): number | null {
    const found = best(theme, choices);
    if (!found) return null;
    const { x, y, side, boxes, reach, faults } = found;
    const name = theme.names.get(side);
    const spot: Spot = { place: theme.place, part: theme.hub.id, x, y, r: theme.r, name: name ? { ...name, box: boxes[1] } : null };
    done.set(theme.place.id, { spot, hub: theme.hub, boxes, reach });
    return faults;
  }

  const all = themes.map((theme) => choicesOf(theme, grid));
  if (all.some((choices) => !choices.length)) return 3;
  // What came up again first, and the largest of it. Where that leaves something that touches, all of
  // it again with those themes first
  let order = themes.map((_, index) => index);
  let faulty: number[] = order;
  for (let start = 0; start < (faulty.length > 3 ? 4 : 12) && faulty.length; start++) {
    done.clear();
    fine = 120;
    for (let round = 0; round < 6; round++) {
      faulty = order.filter((index) => put(themes[index], all[index])! > 0);
      if (round > 1 && !faulty.length) break;
      fine *= 1.8;
    }
    if (faulty.length > 9) break;
    order = [...faulty, ...order.filter((index) => !faulty.includes(index))];
  }
  if (faulty.length) return faulty.length;
  // then by small steps, and once more when the ring has become as small as it can be
  fine = 1e6;
  const fit = (steps: number[]) => {
    for (const by of steps) {
      for (const theme of themes) {
        const { spot } = done.get(theme.place.id)!;
        const around = [-2, -1, 0, 1, 2].flatMap((x) => [-2, -1, 0, 1, 2].map((y): Point => [spot.x + x * by, spot.y + y * by]));
        put(theme, choicesOf(theme, around));
      }
    }
  };
  const spotsNow = () => themes.map((theme) => done.get(theme.place.id)!.spot);
  fit([9, 4]);
  ring = tight(ring, spotsNow(), hubs);
  fit([26, 13, 6, 2]);
  return { spots: spotsNow(), ring };
}

// the ring only as high as it has to be for what is in it
function tight([rx, ry]: Point, spots: Spot[], hubs: Hub[]): Point {
  const inside: Point[] = [
    ...spots
      .filter((spot) => spot.place.isRecurring)
      .map(({ x, y, r }): Point => [x * (1 + r / Math.hypot(x, y)), y * (1 + r / Math.hypot(x, y))]),
    ...hubs.flatMap(({ box }) => [box.y, box.y + box.height].flatMap((y) => [[box.x, y], [box.x + box.width, y]] as Point[])),
  ];
  const least = Math.max(...inside.map(([x, y]) => Math.abs(y) / Math.sqrt(Math.max(0.05, 1 - (x / rx) ** 2))));
  return [rx, Math.min(ry, least + 14)];
}

// a name does not stand between its circle and the middle
const isInward = (side: Side, x: number) => (side === "left" && x > 20) || (side === "right" && x < -20);

// and is best on the side away from it
function costOfSide(side: Side, x: number, y: number, isNear: boolean, half: number): number {
  const sideways = Math.abs(x) / half;
  if (side === "below") return y > 0 ? 4 : 16;
  if (side === "above") return y < 0 ? 4 : 20;
  const isOut = side === "right" ? x > 0 : x < 0;
  return isOut ? (isNear ? 22 : 22 - 26 * sideways) : 60;
}

const isCrossing = (a: Point, b: Point, c: Point, d: Point) => {
  const side = (p: Point, q: Point, r: Point) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]);
  return side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
};

const shifted = (box: Box, x: number, y: number): Box => ({ ...box, x: box.x + x, y: box.y + y });

// from the middle outwards to the upper left corner, without the room nothing needs
function framed(needs: Needs, hubs: Hub[], spots: Spot[], [rx, ry]: Point): Layout {
  const isAround = spots.some((spot) => spot.place.isRecurring);
  const boxes = [...hubs.map((hub) => hub.box), ...spots.flatMap((spot) => [squareOf(spot), ...(spot.name ? [spot.name.box] : [])])];
  const top = Math.min(isAround ? -ry : 0, ...boxes.map((box) => box.y)) - 6;
  const bottom = Math.max(isAround ? ry : 0, ...boxes.map((box) => box.y + box.height)) + 8;
  const [x, y] = [needs.width / 2, -top];
  return {
    edge: null,
    width: needs.width,
    height: Math.ceil(bottom - top),
    middle: { x, y, r: radiusOfMiddle(needs.isSmall) },
    ring: isAround ? { rx, ry } : null,
    hubs: hubs.map((hub) => ({ ...hub, x: hub.x + x, y: hub.y + y, box: shifted(hub.box, x, y) })),
    spots: spots.map((spot) => ({
      ...spot,
      x: spot.x + x,
      y: spot.y + y,
      name: spot.name && { ...spot.name, box: shifted(spot.name.box, x, y) },
    })),
    branches: [],
    ties: [],
  };
}

// what a line goes around: all names and circles but the two it joins
export function groundOf(layout: Layout, ...without: string[]) {
  const { middle, hubs, spots } = layout;
  return {
    rounds: [middle, ...spots.filter((spot) => !without.includes(spot.place.id))],
    boxes: [
      ...hubs.filter((hub) => !without.includes(hub.id)).map((hub) => hub.box),
      ...spots.flatMap((spot) => (spot.name ? [spot.name.box] : [])),
    ],
  };
}

export const NUMBER = 9.5;

// the lines between themes that were in the same answer, and a place on each for its number
export function tiesOf(layout: Layout, pairs: Pair[]): Tie[] {
  if (layout.edge !== null) return bracketsOf(layout, layout.edge, pairs);
  const spotOf = new Map(layout.spots.map((spot) => [spot.place.id, spot]));
  const others = layout.branches.map((branch) => branch.points);
  // no line runs through the number of another
  const numbers: Round[] = [];
  const shortest = [...pairs].sort((a, b) => far(a) - far(b));
  function far({ ids: [a, b] }: Pair) {
    const [from, to] = [spotOf.get(a)!, spotOf.get(b)!];
    return Math.hypot(from.x - to.x, from.y - to.y);
  }
  return shortest.map((pair): Tie => {
    const [a, b] = pair.ids.map((id) => spotOf.get(id)!);
    const ground = { ...groundOf(layout, a.place.id, b.place.id), size: layout };
    const wider = { ...layout.middle, r: layout.middle.r + 5 };
    const free = route(a, b, { ...ground, rounds: [...ground.rounds, ...numbers, wider] }, others);
    // rather through a number than through a name
    const line = free.isClear ? free : route(a, b, ground, others);
    others.push(line.points);
    const own = { ...ground, rounds: [...ground.rounds, ...numbers, a, b] };
    // on its own line, and not where another one passes
    const lines = others.slice(layout.branches.length, -1).flat().map(([x, y]) => ({ x, y, r: 0 }));
    const number = spotOn(line.points, { ...own, rounds: [...own.rounds, ...lines] }, NUMBER) ?? spotOn(line.points, own, NUMBER);
    if (number) numbers.push({ x: number[0], y: number[1], r: NUMBER + 1 });
    return { ...line, pair, number };
  });
}

const straight = (from: Round, to: Round): Line => {
  const points = Array.from({ length: 13 }, (_, step): Point => [
    from.x + ((to.x - from.x) * step) / 12,
    from.y + ((to.y - from.y) * step) / 12,
  ]);
  return { path: `M${from.x.toFixed(1)} ${from.y.toFixed(1)}L${to.x.toFixed(1)} ${to.y.toFixed(1)}`, points, isClear: true };
};

function withLines(layout: Layout, scene: Scene): Layout {
  const { middle, hubs, spots } = layout;
  const at = ({ x, y }: { x: number; y: number }) => ({ x, y, r: 0 });
  const branches = [
    ...hubs.map((hub) => ({ ...straight(middle, at(hub)), part: hub.id, id: null, isNear: !hub.isEmpty })),
    ...spots.map((spot) => ({
      ...straight(at(hubs.find((hub) => hub.id === spot.part)!), spot),
      part: spot.part,
      id: spot.place.id,
      isNear: spot.place.isRecurring,
    })),
  ];
  return withTies({ ...layout, branches }, scene);
}

const withTies = (layout: Layout, scene: Scene): Layout => ({ ...layout, ties: tiesOf(layout, restOf(scene.pairs).pairs) });

// how far the lines between themes go around, and much more for one that cannot
const tangle = ({ ties }: Layout) =>
  ties.reduce((sum, { points, isClear, number }) => {
    const long = points.slice(1).reduce((all, [x, y], index) => all + Math.hypot(x - points[index][0], y - points[index][1]), 0);
    const [start, end] = [points[0], points[points.length - 1]];
    return sum + long - Math.hypot(end[0] - start[0], end[1] - start[1]) + (isClear ? 0 : 5000) + (number ? 0 : 2000);
  }, 0);

// with more themes than this a list is easier to read
const MOST = 24;

export const isList = (scene: Scene, isTall: boolean) => isTall || scene.places.length > MOST;

// how much higher than wide a map may be
const HIGHEST = 1.9;

const known = new WeakMap<Scene, Map<string, Layout>>();

// The lowest map that has room for everything, or nearly the lowest where its lines are better
export function layoutOf(needs: Needs): Layout {
  const { scene, width, isTall, isSmall, measure } = needs;
  const key = [Math.round(width), isTall, isSmall, Object.values(needs.areas).join(), Math.round(measure("Depth Map", 15, 600))].join(" ");
  const before = known.get(scene)?.get(key);
  if (before) return before;

  if (!known.has(scene)) known.set(scene, new Map());
  if (isList(scene, isTall)) {
    const layout = withTies(uprightOf(needs), scene);
    known.get(scene)!.set(key, layout);
    return layout;
  }

  const need = themesOf(needs, hubsOf(needs, 0)).reduce((sum, { r, names }) => {
    const name = names.get("below");
    return sum + (Math.max(2 * r, name?.box.width ?? 0) + 13) * (2 * r + (name ? name.box.height + 6 : 0) + 13);
  }, 0);
  let best: { layout: Layout; cost: number } | null = null;
  // a few more when a line cannot go around
  for (let tries = 0, height = Math.max(isSmall ? Math.max(290, width * 0.6) : 430, (need / width) * 1.5 + 60); height < width * (isSmall ? 2.4 : HIGHEST); height *= 1.07) {
    const hubs = hubsOf(needs, height);
    const found = settle(needs, hubs, themesOf(needs, hubs), height);
    if (typeof found === "number") {
      if (found > 9) height *= 1.1;
      continue;
    }
    const layout = withLines(framed(needs, hubs, found.spots, found.ring), scene);
    const cost = tangle(layout) + layout.height * 0.5;
    if (!best || cost < best.cost) best = { layout, cost };
    if (++tries > (isSmall ? 0 : 1) && (best.cost < 2000 || tries > 6)) break;
  }
  const layout = best?.layout ?? withTies(uprightOf(needs), scene);
  known.get(scene)!.set(key, layout);
  return layout;
}
