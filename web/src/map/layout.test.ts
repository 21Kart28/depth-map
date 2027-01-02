import { expect, test } from "vitest";
import codebook from "../../../src/depthmap/data/codebook.json";
import type { ClientPage } from "../api";
import { worldAt } from "../demo/world";
import { type Given, MAYA, manyAnswers, pageOf } from "../fakePage";
import { columnsOf, zoneOf } from "./columns";
import { type Layout, type Spot, type Tie, dotsIn, layoutOf, radiusOf, restOf, tiesOf } from "./layout";
import type { Round } from "./lines";
import { type Box, type Measure, overlap, wrap } from "./names";
import { type Scene, sceneOf } from "./scene";
import { subjectOfPage } from "./subject";

// about as wide as the typeface of the page is
const measure: Measure = (text, size, weight) => text.length * size * (weight > 500 ? 0.55 : 0.52);

// every theme of the list, some of them often
const everything = (): Given[] =>
  Array.from({ length: 60 }, (_, index) => ({
    on: new Date(Date.UTC(2026, 6, 1 + index * 3)).toISOString().slice(0, 10),
    text: `Answer ${index}`,
    themes: [...new Set([index % 29, (index * index) % 11, (index * 7) % 29])].map((at) => codebook.codes[at].id),
  }));

const PAGES: [name: string, page: ClientPage][] = [
  ["3 answers", pageOf(MAYA.slice(0, 3))],
  ["12 answers", pageOf(MAYA.slice(0, 12))],
  ["18 answers", pageOf(MAYA)],
  ["24 answers", pageOf(manyAnswers(24))],
  ["60 answers", pageOf(manyAnswers(60))],
  ["every theme", pageOf(everything())],
  ...Object.values(worldAt(Date.parse("2027-01-02T12:00:00Z")).pages)
    .filter((page) => page.answers.length > 0)
    .map((page): [string, ClientPage] => [`the demo, ${page.name}`, page]),
];
const SHEETS = [
  ["wide", { width: 1104, isTall: false, isSmall: false }],
  ["beside a list", { width: 800, isTall: false, isSmall: false }],
  ["laptop", { width: 656, isTall: false, isSmall: false }],
  ["tablet", { width: 704, isTall: false, isSmall: false }],
  ["small", { width: 480, isTall: false, isSmall: true }],
  ["small on a phone", { width: 336, isTall: false, isSmall: true }],
  ["upright", { width: 352, isTall: true, isSmall: false }],
  ["upright and narrow", { width: 320, isTall: true, isSmall: false }],
] as const;
const CASES = PAGES.flatMap(([amount, page]) => SHEETS.map(([sheet, size]) => [amount, sheet, page, size] as const));

const sceneOn = (page: ClientPage) => sceneOf(page.map, subjectOfPage(page).fresh);
const mapOf = (scene: Scene, page: ClientPage, size: (typeof SHEETS)[number][1]) =>
  layoutOf({ scene, areas: subjectOfPage(page).areas, measure, ...size });

const squareOf = ({ x, y, r }: Round): Box => ({ x: x - r, y: y - r, width: 2 * r, height: 2 * r });
const touches = ({ x, y, r }: Round, box: Box, room: number) =>
  Math.hypot(
    x - Math.max(box.x, Math.min(box.x + box.width, x)),
    y - Math.max(box.y, Math.min(box.y + box.height, y)),
  ) < r + room;

// what lies on something else, in words
function clashes({ spots, hubs, middle }: Pick<Layout, "spots"> & Partial<Layout>): string[] {
  const found: string[] = [];
  const pills = (hubs ?? []).map((hub) => ({ id: hub.id, box: hub.box }));
  const names = spots.flatMap((spot) => (spot.name ? [{ id: spot.place.id, box: spot.name.box }] : []));
  const rounds: (Round & { id: string })[] = spots.map((spot) => ({ ...spot, id: spot.place.id }));
  if (middle) rounds.push({ ...middle, id: "middle" });
  const boxes = [...names, ...pills];
  boxes.forEach((a, index) => {
    for (const b of boxes.slice(index + 1)) if (overlap(a.box, b.box, 3)) found.push(`${a.id} on ${b.id}`);
    for (const b of rounds) if (touches(b, a.box, 3)) found.push(`the name of ${a.id} on the circle of ${b.id}`);
  });
  rounds.forEach((a, index) => {
    for (const b of rounds.slice(index + 1)) {
      if (Math.hypot(a.x - b.x, a.y - b.y) < a.r + b.r + 4) found.push(`the circles of ${a.id} and ${b.id}`);
    }
  });
  return found;
}

// the names and strange circles a line runs over, looked at closely
function crossed(line: { points: [number, number][] }, { spots, hubs, middle }: Layout, own: string[]): string[] {
  const found = new Set<string>();
  line.points.slice(1).forEach((to, index) => {
    const from = line.points[index];
    const steps = Math.ceil(Math.hypot(to[0] - from[0], to[1] - from[1]) / 2);
    for (let step = 0; step <= steps; step++) {
      const [x, y] = [0, 1].map((axis) => from[axis] + ((to[axis] - from[axis]) * step) / Math.max(1, steps));
      const point = { x, y, r: 0 };
      for (const spot of spots) {
        if (spot.name && touches(point, spot.name.box, 1)) found.add(`name of ${spot.place.id}`);
        if (!own.includes(spot.place.id) && Math.hypot(x - spot.x, y - spot.y) < spot.r + 1) found.add(spot.place.id);
      }
      for (const hub of hubs) if (!own.includes(hub.id) && touches(point, hub.box, 1)) found.add(hub.id);
      if (!own.includes("middle") && Math.hypot(x - middle.x, y - middle.y) < middle.r + 1) found.add("middle");
    }
  });
  return [...found];
}

test.each(CASES)("%s, %s: no name and no circle touches another", (_, __, page, size) => {
  const layout = mapOf(sceneOn(page), page, size);
  expect(clashes(layout)).toEqual([]);
  for (const spot of layout.spots) {
    for (const box of [squareOf(spot), ...(spot.name ? [spot.name.box] : [])]) {
      expect(box.x).toBeGreaterThanOrEqual(0);
      expect(box.y).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width).toBeLessThanOrEqual(layout.width);
      expect(box.y + box.height).toBeLessThanOrEqual(layout.height);
    }
    expect(spot.name?.size ?? 13).toBeGreaterThanOrEqual(13);
  }
});

test.each(CASES)("%s, %s: no line runs over a name or a strange circle", (_, __, page, size) => {
  const scene = sceneOn(page);
  const layout = mapOf(scene, page, size);
  for (const branch of layout.branches) {
    const own = branch.id ? [branch.id, branch.part] : ["middle", ...(layout.edge !== null ? layout.hubs.map((hub) => hub.id) : [branch.part])];
    expect(crossed(branch, layout, own)).toEqual([]);
  }
  const check = (ties: Tie[]) => {
    for (const tie of ties) {
      expect([tie.pair.ids, crossed(tie, layout, tie.pair.ids)]).toEqual([tie.pair.ids, []]);
      const number = { x: tie.number![0], y: tie.number![1], r: 9 };
      for (const spot of layout.spots) {
        expect(Math.hypot(number.x - spot.x, number.y - spot.y)).toBeGreaterThan(spot.r + 9);
        if (spot.name) expect(touches(number, spot.name.box, 0)).toBe(false);
      }
    }
  };
  check(layout.ties);
  // a small map opens the large one, and shows no more lines
  if (size.isSmall) return;
  for (const place of scene.places) check(tiesOf(layout, scene.pairs.filter((pair) => pair.ids.includes(place.id))));
});

test.each(CASES)("%s, %s: what came up again is nearer to the middle than the rest", (_, __, page, size) => {
  const { spots, middle, ring } = mapOf(sceneOn(page), page, size);
  const far = (spot: Spot) =>
    ring ? Math.hypot((spot.x - middle.x) / ring.rx, (spot.y - middle.y) / ring.ry) : Math.abs(spot.x - middle.x);
  const [again, rest] = [true, false].map((is) => spots.filter((spot) => spot.place.isRecurring === is).map(far));
  if (again.length && rest.length) expect(Math.max(...again)).toBeLessThan(Math.min(...rest));
});

test.each(PAGES)("%s: in the columns nothing touches, and a theme is on the side of most of its marks", (_, page) => {
  const scene = sceneOn(page);
  for (const [width, isTall] of [[1104, false], [800, false], [352, true]] as const) {
    const { spots, zones } = columnsOf(scene, width, isTall, measure);
    expect(spots).toHaveLength(scene.places.length);
    expect(clashes({ spots })).toEqual([]);
    for (const spot of spots) {
      const zone = zones[zoneOf(spot.place)];
      expect(spot.x - spot.r).toBeGreaterThanOrEqual(zone.x);
      expect(spot.x + spot.r).toBeLessThanOrEqual(zone.x + zone.width);
      expect(spot.y - spot.r).toBeGreaterThanOrEqual(zone.y);
      expect(spot.y + spot.r).toBeLessThanOrEqual(zone.y + zone.height);
    }
  }
});

test("the same answers give the same map, and the parts of life keep their direction", () => {
  const size = SHEETS[1][1];
  const [first, second] = [pageOf(MAYA), pageOf(MAYA)].map((page) => mapOf(sceneOn(page), page, size));
  expect(second.spots.map(({ x, y }) => [x, y])).toEqual(first.spots.map(({ x, y }) => [x, y]));
  const maps = PAGES.map(([, page]) => mapOf(sceneOn(page), page, size)).filter((layout) => layout.edge === null);
  expect(maps.length).toBeGreaterThan(6);
  const turns = maps.map(({ hubs, middle }) => {
    return hubs.map((hub) => [hub.id, Math.sign(Math.round((hub.x - middle.x) / 20)), Math.sign(Math.round((hub.y - middle.y) / 20))]);
  });
  for (const turn of turns) expect(turn).toEqual(turns[0]);
});

test("a circle grows with its answers up to a limit, and holds a dot for each that does not touch the next", () => {
  let before = 0;
  for (let count = 1; count <= 60; count++) {
    const r = radiusOf(count);
    expect(r).toBeGreaterThanOrEqual(before);
    expect(r).toBeLessThanOrEqual(56);
    before = r;
    const { at, size } = dotsIn(count, r);
    expect(at).toHaveLength(count);
    at.forEach(([x, y], index) => {
      expect(Math.hypot(x, y) + size * 1.25).toBeLessThan(r);
      for (const [otherX, otherY] of at.slice(index + 1)) expect(Math.hypot(x - otherX, y - otherY)).toBeGreaterThan(size * 2.5);
    });
  }
});

test("pairs are counted from the answers, and a map at rest shows no more than eight", () => {
  const page = pageOf(MAYA);
  const { pairs } = sceneOn(page);
  for (const { ids, answers } of pairs) {
    const both = page.answers.filter((answer) => ids.every((id) => answer.themes.includes(id)));
    expect(answers).toEqual(both.map((answer) => answer.id));
  }
  const many = restOf(sceneOn(pageOf(everything())).pairs);
  expect(many.pairs.length).toBeLessThanOrEqual(8);
  expect(many.pairs.every((pair) => pair.answers.length >= many.least)).toBe(true);
  expect(restOf(pairs).least).toBe(2);
});

test("no small word is left alone on a line where the width allows better", () => {
  const long = (text: string) => text.length;
  expect(wrap("Seeing it another way", 17, long)).toEqual(["Seeing it", "another way"]);
  expect(wrap("Holding something back", 18, long)).toEqual(["Holding", "something back"]);
  expect(wrap("Reasons to keep things as they are", 20, long)).toEqual(["Reasons to keep", "things as they are"]);
});
