import { expect, test } from "vitest";
import { arc, covers, wordsAt } from "./lines";

const YOU = { left: 180, right: 220, top: 80, bottom: 120 };
// a branch button on each side of "You"
const LEFT = { left: 110, right: 170, top: 80, bottom: 120 };
const RIGHT = { left: 230, right: 290, top: 180, bottom: 220 };
const onLeft = (y: number, end = 20) => ({ start: 100, end, y, branch: LEFT });
const onRight = (y: number, end = 380) => ({ start: 300, end, y, branch: RIGHT });

test("a connection goes around the themes between its two ends", () => {
  const [from, long, to] = [onRight(0, 340), onRight(50, 380), onRight(100, 350)];
  expect(arc(from, to, [from, to], YOU, 500).top.x).toBeLessThan(380);
  expect(arc(from, to, [from, long, to], YOU, 500).top.x).toBeGreaterThan(380);
});

test("on the left side it goes around the other way, and stays on the map", () => {
  const [from, to] = [onLeft(0, 40), onLeft(100, 10)];
  expect(arc(from, to, [from, to], YOU, 400).top).toEqual({ x: 6, y: 50 });
});

test("a connection between the two sides goes under the button of a branch, never behind it", () => {
  const { path } = arc(onLeft(100), onRight(200), [], YOU, 400);
  expect(path).toMatch(/^M100 100C.* 110 125H170C.* 230 225H290C.* 300 200$/);
});

test("it goes straight on when the theme is below its branch", () => {
  expect(arc(onLeft(150), onRight(200), [], YOU, 400).path).toMatch(/^M100 150C.* 110 150H170/);
});

test("it goes under You when it would go behind it", () => {
  const right = { ...onRight(100), branch: { ...RIGHT, top: 80, bottom: 120 } };
  expect(arc(onLeft(100), right, [], { ...YOU, bottom: 130 }, 400).top).toEqual({ x: 200, y: 140 });
});

test("the words on a connection leave the middle of the map readable", () => {
  const spot = wordsAt({ x: 200, y: 110 }, onLeft(100), onRight(120), YOU, [LEFT, RIGHT], 400);
  expect(spot.y).toBeGreaterThan(YOU.bottom);
});

test("on a narrow map they go beside a branch the line goes past", () => {
  const branch = { left: 40, right: 140, top: 100, bottom: 140 };
  const between = { left: 40, right: 150, top: 200, bottom: 240 };
  const stem = (y: number) => ({ start: 60, end: 200, y, branch });
  const you = { left: 0, right: 50, top: 0, bottom: 50 };
  const spot = wordsAt({ x: 280, y: 260 }, stem(160), stem(340), you, [branch, between], 320);
  expect(spot).toEqual({ x: 280, y: 220 });
});

test("words that would lie on a name are found, also when they are pushed in from the edge", () => {
  const name = { left: 100, right: 250, top: 40, bottom: 90 };
  expect(covers({ x: 6, y: 70 }, [name], 400)).toBe(true);
  expect(covers({ x: 40, y: 120 }, [name], 400)).toBe(false);
  expect(covers({ x: 310, y: 70 }, [name], 400)).toBe(false);
});
