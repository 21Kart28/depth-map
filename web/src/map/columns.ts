import { LINE, type Spot, radiusOf } from "./layout";
import { type Measure, wrap } from "./names";
import { type Place, type Scene, count } from "./scene";

// The same circles in three columns, by the marks the person gave. Without the parts of life and
// without lines
export const ZONES = ["Got in the way", "Mixed or not marked", "Helped"];

export type Zone = { title: string; x: number; y: number; width: number; height: number; isEmpty: boolean };
export type Columns = { width: number; height: number; zones: Zone[]; spots: Spot[] };

// one mark does not speak for a theme: it goes to a side when more than half of its answers do
export function zoneOf(place: Place): 0 | 1 | 2 {
  const [helped, hindered] = [count(place, "helped"), count(place, "hindered")];
  const half = place.moments.length / 2;
  if (helped > half && helped > hindered) return 2;
  return hindered > half && hindered > helped ? 0 : 1;
}

const HEAD = 44;
const GAP = 18;

// On a wide screen the columns stand side by side, each as wide as its themes need. On a narrow one
// they lie one under the other
export function columnsOf(scene: Scene, width: number, isTall: boolean, measure: Measure): Columns {
  const groups = ZONES.map((_, zone) => scene.places.filter((place) => zoneOf(place) === zone));
  const cell = isTall ? 108 : 132;
  const least = isTall ? width : Math.max(cell + 16, width * 0.2);
  const open = width - 3 * least;
  const total = groups.reduce((sum, group) => sum + Math.max(0, group.length - 2), 0) || 1;
  const wide = groups.map((group) => (isTall ? width : least + (open * Math.max(0, group.length - 2)) / total));

  const spots: Spot[] = [];
  const zones: Zone[] = [];
  let [x, y] = [0, 0];
  groups.forEach((group, index) => {
    const across = Math.max(1, Math.floor((wide[index] - 8) / cell));
    const columns = Math.min(across, Math.max(1, group.length));
    let top = y + HEAD;
    for (let start = 0; start < group.length; start += columns) {
      const row = group.slice(start, start + columns).map((place) => {
        const size = place.isRecurring ? 14 : 13;
        const weight = place.isRecurring ? 600 : 450;
        const lines = wrap(place.label, cell - 10, (text) => measure(text, size, weight));
        const long = Math.ceil(Math.max(...lines.map((text) => measure(text, size, weight)))) + 2;
        return { place, size, lines, long, high: Math.ceil(lines.length * size * LINE), r: radiusOf(place.moments.length, isTall) };
      });
      const most = Math.max(...row.map(({ r }) => r));
      const step = wide[index] / row.length > cell * 1.25 ? cell * 1.25 : wide[index] / row.length;
      const from = x + (wide[index] - step * row.length) / 2;
      row.forEach((one, column) => {
        const middle = from + step * (column + 0.5);
        const below = top + 2 * most + 6;
        spots.push({
          place: one.place,
          part: one.place.area ?? "",
          x: middle,
          y: top + most + (most - one.r),
          r: one.r,
          name: {
            lines: one.lines,
            size: one.size,
            side: "below",
            box: { x: middle - one.long / 2, y: below, width: one.long, height: one.high },
          },
        });
      });
      top += 2 * most + 6 + Math.max(...row.map(({ high }) => high)) + GAP;
    }
    zones.push({ title: ZONES[index], x, y, width: wide[index], height: Math.max(HEAD + 20, top - y), isEmpty: group.length === 0 });
    if (isTall) y += zones[index].height;
    else x += wide[index];
  });
  const height = isTall ? y : Math.max(...zones.map((zone) => zone.height));
  if (!isTall) for (const zone of zones) zone.height = height;
  return { width, height: Math.ceil(height), zones, spots };
}
