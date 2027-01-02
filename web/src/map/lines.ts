import type { Box, Point } from "./names";

// Lines on the map: each is a curve from one circle to another that goes around every name and every
// other circle
export type Round = { x: number; y: number; r: number };
// with a size, nothing leaves the sheet
export type Ground = { rounds: Round[]; boxes: Box[]; size?: { width: number; height: number } };
export type Line = { path: string; points: Point[]; isClear: boolean };

// a line is looked at every so many pixels
const APART = 7;
const stepsOf = (length: number) => Math.max(12, Math.ceil((length * 1.2) / APART));

// whether a point is on a circle or a name, or nearer to it than that
export const isHit = (x: number, y: number, { rounds, boxes, size }: Ground, room: number) =>
  (size !== undefined && (x < room || y < room || x > size.width - room || y > size.height - room)) ||
  rounds.some((round) => Math.hypot(x - round.x, y - round.y) < round.r + room) ||
  boxes.some(
    (box) => x > box.x - room && x < box.x + box.width + room && y > box.y - room && y < box.y + box.height + room,
  );

const print = ([x, y]: Point) => `${x.toFixed(1)} ${y.toFixed(1)}`;

// the point on the edge of a circle that looks at another point
function edge(from: Round, to: Point, room: number): Point {
  const length = Math.hypot(to[0] - from.x, to[1] - from.y) || 1;
  const share = (from.r + room) / length;
  return [from.x + (to[0] - from.x) * share, from.y + (to[1] - from.y) * share];
}

const crosses = (a: Point, b: Point, c: Point, d: Point) => {
  const side = (p: Point, q: Point, r: Point) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]);
  return side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0;
};

// eight pieces are enough to see whether two lines cross
const coarse = (points: Point[]) =>
  Array.from({ length: 9 }, (_, step) => points[Math.round((step / 8) * (points.length - 1))]);

function crossings(line: Point[], others: Point[][]): number {
  const points = coarse(line);
  let count = 0;
  for (const other of others.map(coarse)) {
    for (let i = 1; i < points.length; i++) {
      for (let j = 1; j < other.length; j++) {
        if (crosses(points[i - 1], points[i], other[j - 1], other[j])) count++;
      }
    }
  }
  return count;
}

const BENDS = [0, 0.08, -0.08, 0.16, -0.16, 0.26, -0.26, 0.38, -0.38, 0.52, -0.52, 0.7, -0.7, 0.95, -0.95, 1.25, -1.25];
// where along the way the bend is
const LEANS = [0, 0.22, -0.22];

// how far a line stays from names and circles, if there is a way that lets it
export const CLEAR = 6;

// a line ends a little under the circle, which covers its end
const UNDER = -6;

// The calmest curve that touches nothing. others: lines that are there already, which it crosses only
// where it has to
export function route(from: Round, to: Round, ground: Ground, others: Point[][] = [], room = UNDER): Line {
  const [dx, dy] = [to.x - from.x, to.y - from.y];
  const length = Math.hypot(dx, dy) || 1;
  const steps = stepsOf(length);
  const near = within(ground, from, to, length * 0.9 + 60);
  let best: (Line & { cost: number }) | null = null;
  for (const bend of BENDS) {
    for (const lean of bend ? LEANS : [0]) {
      const base = Math.abs(bend) * 1.3 + Math.abs(lean) * 0.5;
      if (best && best.cost <= base) continue;
      const middle: Point = [
        from.x + dx * (0.5 + lean) - dy * bend,
        from.y + dy * (0.5 + lean) + dx * bend,
      ];
      const [start, end] = [edge(from, middle, room), edge(to, middle, room)];
      const points = curve(start, middle, end, steps);
      if (points.some(([x, y]) => isHit(x, y, near, CLEAR))) continue;
      const cost = base + crossings(points, others) * 0.3;
      if (!best || cost < best.cost) {
        best = { cost, points, isClear: true, path: `M${print(start)}Q${print(middle)} ${print(end)}` };
      }
    }
  }
  return best ?? winding(from, to, near, others, room) ?? around(from, to, ground, room, 4, 6) ?? around(from, to, ground, room, 2, 4) ?? direct(from, to, room);
}

const TURNS = [0, 0.14, -0.14, 0.28, -0.28, 0.45, -0.45, 0.65, -0.65];

// a curve with two bends, for where one with a single bend touches something
function winding(from: Round, to: Round, ground: Ground, others: Point[][], room: number): Line | null {
  const [dx, dy] = [to.x - from.x, to.y - from.y];
  const steps = stepsOf(Math.hypot(dx, dy));
  let best: (Line & { cost: number }) | null = null;
  for (const first of TURNS) {
    for (const second of TURNS) {
      const base = Math.abs(first) + Math.abs(second) + Math.abs(first - second) * 0.6;
      if (best && best.cost <= base) continue;
      const one: Point = [from.x + dx * 0.3 - dy * first, from.y + dy * 0.3 + dx * first];
      const two: Point = [from.x + dx * 0.7 - dy * second, from.y + dy * 0.7 + dx * second];
      const [start, end] = [edge(from, one, room), edge(to, two, room)];
      const points = Array.from({ length: steps + 1 }, (_, step): Point => {
        const t = step / steps;
        const at = (axis: number) =>
          (1 - t) ** 3 * start[axis] + 3 * t * (1 - t) ** 2 * one[axis] + 3 * t * t * (1 - t) * two[axis] + t ** 3 * end[axis];
        return [at(0), at(1)];
      });
      if (points.some(([x, y]) => isHit(x, y, ground, CLEAR - 1))) continue;
      const cost = base + crossings(points, others) * 0.3;
      if (!best || cost < best.cost) {
        best = { cost, points, isClear: true, path: `M${print(start)}C${print(one)} ${print(two)} ${print(end)}` };
      }
    }
  }
  return best;
}

function curve(start: Point, middle: Point, end: Point, steps: number): Point[] {
  return Array.from({ length: steps + 1 }, (_, step): Point => {
    const t = step / steps;
    return [0, 1].map((axis) => (1 - t) ** 2 * start[axis] + 2 * t * (1 - t) * middle[axis] + t ** 2 * end[axis]) as Point;
  });
}

// only what the curves can reach
function within(ground: Ground, from: Round, to: Round, reach: number): Ground {
  const [x, y] = [(from.x + to.x) / 2, (from.y + to.y) / 2];
  return {
    size: ground.size,
    rounds: ground.rounds.filter((round) => Math.hypot(round.x - x, round.y - y) < reach + round.r + 60),
    boxes: ground.boxes.filter(
      (box) => Math.hypot(box.x + box.width / 2 - x, box.y + box.height / 2 - y) < reach + box.width / 2 + 60,
    ),
  };
}

// what is left where there is no way at all
const direct = (from: Round, to: Round, room: number): Line => {
  const [start, end] = [edge(from, [to.x, to.y], room), edge(to, [from.x, from.y], room)];
  return { path: `M${print(start)}L${print(end)}`, points: [...between(start, end, 8), end], isClear: false };
};

// Where no single curve fits: the shortest way through the gaps, square by square, and then rounded.
// clear: how far it stays from everything. cell: the size of a square
function around(from: Round, to: Round, ground: Ground, room: number, clear: number, cell: number): Line | null {
  const all = [...ground.boxes, ...ground.rounds.map(({ x, y, r }) => ({ x: x - r, y: y - r, width: 2 * r, height: 2 * r }))];
  const left = Math.min(from.x, to.x, ...all.map((box) => box.x)) - 30;
  const top = Math.min(from.y, to.y, ...all.map((box) => box.y)) - 30;
  const columns = Math.ceil((Math.max(from.x, to.x, ...all.map((box) => box.x + box.width)) + 30 - left) / cell);
  const rows = Math.ceil((Math.max(from.y, to.y, ...all.map((box) => box.y + box.height)) + 30 - top) / cell);
  const at = (index: number): Point => [left + ((index % columns) + 0.5) * cell, top + (Math.floor(index / columns) + 0.5) * cell];
  const indexOf = ({ x, y }: Round) => Math.floor((y - top) / cell) * columns + Math.floor((x - left) / cell);

  const isTaken = Array.from({ length: columns * rows }, (_, index) => isHit(...at(index), ground, clear));
  const [start, goal] = [indexOf(from), indexOf(to)];
  isTaken[start] = isTaken[goal] = false;
  const cost = new Float64Array(columns * rows).fill(Infinity);
  const back = new Int32Array(columns * rows).fill(-1);
  cost[start] = 0;
  // squares by their cost in steps of one: near enough to the order a heap would give
  const lists: number[][] = [[start]];
  const isDone = new Uint8Array(columns * rows);
  for (let turn = 0; turn < lists.length && !isDone[goal]; turn++) {
    for (const index of lists[turn] ?? []) {
      if (isDone[index]) continue;
      isDone[index] = 1;
      const column = index % columns;
      for (const [x, y] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]) {
        const next = index + y * columns + x;
        if (column + x < 0 || column + x >= columns || next < 0 || next >= cost.length || isTaken[next]) continue;
        const total = cost[index] + Math.hypot(x, y);
        if (total >= cost[next]) continue;
        cost[next] = total;
        back[next] = index;
        (lists[Math.ceil(total)] ??= []).push(next);
      }
    }
  }
  if (!isDone[goal]) return null;
  const way: Point[] = [[to.x, to.y]];
  for (let index = back[goal]; index > 0 && index !== start; index = back[index]) way.push(at(index));
  way.push([from.x, from.y]);
  way.reverse();
  const line = smooth(taut(way, ground, clear), from, to, ground, room, clear);
  return line.isClear ? line : null;
}

// leaves out every corner that is not needed to get past something
function taut(way: Point[], ground: Ground, clear: number): Point[] {
  const isFree = (a: Point, b: Point) => between(a, b, 4).every(([x, y]) => !isHit(x, y, ground, clear - 0.5));
  const kept = [way[0]];
  for (let at = 0; at < way.length - 1; ) {
    let next = way.length - 1;
    while (next > at + 1 && !isFree(way[at], way[next])) next--;
    kept.push(way[next]);
    at = next;
  }
  return kept;
}

// points on a straight line, this far from each other
function between(a: Point, b: Point, apart: number): Point[] {
  const steps = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / apart));
  return Array.from({ length: steps }, (_, step): Point => [
    a[0] + ((b[0] - a[0]) * step) / steps,
    a[1] + ((b[1] - a[1]) * step) / steps,
  ]);
}

// bends the corners like a thin rod would, as far as nothing is in the way
function smooth(way: Point[], from: Round, to: Round, ground: Ground, room: number, clear: number): Line {
  const ends = [edge(from, way[1], room), edge(to, way[way.length - 2], room)];
  const corners = [ends[0], ...way.slice(1, -1), ends[1]];
  const points = [...corners.slice(1).flatMap((corner, index) => between(corners[index], corner, APART)), ends[1]];
  for (let round = 0; round < 300; round++) {
    for (let index = 1; index < points.length - 1; index++) {
      const at = (by: number) => points[Math.max(0, Math.min(points.length - 1, index + by))];
      const [x, y] = [0, 1].map((axis) => {
        const wanted = (4 * (at(-1)[axis] + at(1)[axis]) - at(-2)[axis] - at(2)[axis]) / 6;
        return points[index][axis] + (wanted - points[index][axis]) * 0.6;
      });
      if (!isHit(x, y, ground, clear)) points[index] = [x, y];
    }
  }
  let path = `M${print(points[0])}`;
  points.slice(1, -1).forEach((point, index) => {
    const next = index === points.length - 3 ? points[points.length - 1] : middleOf(point, points[index + 2]);
    path += `Q${print(point)} ${print(next)}`;
  });
  if (points.length < 3) path += `L${print(points[points.length - 1])}`;
  return { path, points, isClear: !points.some(([x, y]) => isHit(x, y, ground, 1)) };
}

const middleOf = (a: Point, b: Point): Point => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];

// the place on a line for its number, with the most room around it. Null where there is none
export function spotOn(points: Point[], ground: Ground, size: number): Point | null {
  // from the middle of the line towards both ends
  const shares = Array.from({ length: 19 }, (_, step) => 0.5 + Math.ceil(step / 2) * (step % 2 ? -0.04 : 0.04));
  const spots = shares.map((share) => points[Math.round(share * (points.length - 1))]);
  return spots.find(([x, y]) => !isHit(x, y, ground, size + 3)) ?? spots.find(([x, y]) => !isHit(x, y, ground, size)) ?? null;
}
