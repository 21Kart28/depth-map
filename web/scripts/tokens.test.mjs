// @vitest-environment node
import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

const tokens = readFileSync(new URL("../src/tokens.css", import.meta.url), "utf8");

const COLORS = new Map(
  [...tokens.matchAll(/(--[\w-]+): light-dark\((#\w{6}), (#\w{6})\)/g)].map((m) => [m[1], [m[2], m[3]]]),
);

// WCAG 2: relative luminance, and the contrast of two colors
function light(color) {
  const [r, g, b] = [1, 3, 5].map((at) => {
    const part = parseInt(color.slice(at, at + 2), 16) / 255;
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a, b) {
  const [low, high] = [light(a), light(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
}

const PAPER = ["--page", "--side", "--tint-1", "--tint-2"];
const WORDS = ["--ink", "--quiet", "--accent", "--helped", "--hindered", "--new", "--alert"];

const PARTS = [...COLORS.keys()].filter((name) => name.startsWith("--part-"));

const pairs = (fronts, backs, least) =>
  fronts.flatMap((front) => backs.map((back) => [front, back, least]));

test.each([
  ...pairs(WORDS, PAPER, 4.5),
  // the word on a main button
  ...pairs(["--page"], ["--accent", "--ink"], 4.5),
  // names on the map, and the answer under the map of the first page
  ...pairs(["--ink", "--quiet"], ["--ring"], 4.5),
  // what is no text: borders of boxes, and the circles and marks of the map
  ...pairs(["--edge"], ["--page", "--side"], 3),
  ...pairs(PARTS, ["--page", "--ring"], 3),
  ...pairs(["--live"], ["--page"], 3),
])("%s on %s", (front, back, least) => {
  for (const side of [0, 1]) {
    expect(contrast(COLORS.get(front)[side], COLORS.get(back)[side])).toBeGreaterThanOrEqual(least);
  }
});

// a mark lies on the color of its part, which map.css mixes into the page
test.each(["--ink", "--helped", "--hindered", "--new"])("%s in the circle of every part", (mark) => {
  const css = readFileSync(new URL("../src/map/map.css", import.meta.url), "utf8");
  const share = Math.max(...[...css.matchAll(/--share: (\d+)%/g)].map((found) => Number(found[1]))) / 100;
  expect(share).toBeGreaterThan(0);
  expect(PARTS).toHaveLength(8);
  for (const part of PARTS) {
    for (const side of [0, 1]) {
      const [front, back] = [part, "--page"].map((name) => COLORS.get(name)[side]);
      const mixed = [1, 3, 5].map((at) => {
        const [a, b] = [front, back].map((color) => parseInt(color.slice(at, at + 2), 16));
        return Math.round(a * share + b * (1 - share)).toString(16).padStart(2, "0");
      });
      expect(contrast(COLORS.get(mark)[side], `#${mixed.join("")}`)).toBeGreaterThanOrEqual(3);
    }
  }
});
