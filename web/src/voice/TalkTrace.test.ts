import { expect, test } from "vitest";
import { trace } from "./TalkTrace";

// "M1 2L3 4Z" as [[1, 2], [3, 4]]
const points = (path: string) =>
  path.replace(/[MZ]|H.*/g, "").split("L").map((point) => point.split(" ").map(Number));

test("louder is deeper, and the newest sound is on the right", () => {
  const { line, y } = trace([0, 0, 0, 1, 1], 5);
  const [newest, ...older] = points(line);
  expect(newest[1]).toBe(Number(y));
  expect(newest[1]).toBeGreaterThan(points(line).at(-2)![1]);
  expect(older.every(([x], i) => x < [newest, ...older][i][0])).toBe(true);
});

test("the ground moves to the left between two levels", () => {
  const depths = [0, 1, 0, 0];
  const deepest = (head: number) => points(trace(depths, head).line).reduce((a, b) => (b[1] > a[1] ? b : a));
  expect(deepest(3.5)[0]).toBeLessThan(deepest(3)[0]);
});

test("each tint begins where the one above it ends", () => {
  const { line, bands } = trace(Array.from({ length: 900 }, (_, i) => (i % 9) / 9), 900);
  const count = points(line).length;
  const halves = bands.map((band) => [points(band).slice(0, count), points(band).slice(count).reverse()]);
  expect(halves[0][0]).toEqual(points(line));
  for (let i = 1; i < halves.length; i++) expect(halves[i][0]).toEqual(halves[i - 1][1]);
  for (const [above, under] of halves) expect(above.every(([, y], i) => y < under[i][1])).toBe(true);
});

test("is flat before the first sound", () => {
  expect(trace([], 0).line).toMatch(/^M753\.0 7\.0L745\.0 7H0$/);
});
