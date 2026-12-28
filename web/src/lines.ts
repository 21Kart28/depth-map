export type Box = { left: number; right: number; top: number; bottom: number };

// the line under a theme's name. It starts at the end nearest its branch
export type Stem = { start: number; end: number; y: number; branch: Box };

type Point = { x: number; y: number };

const at = (...numbers: number[]) => numbers.map((n) => Math.round(n * 10) / 10).join(" ");
const middle = (box: Box) => (box.top + box.bottom) / 2;
const center = (box: Box) => (box.left + box.right) / 2;

// down from one box, then a rounded corner into the next
function elbow(x: number, top: number, endX: number, endY: number): string {
  const corner = Math.min(10, endX - x);
  return `M${at(x, top)}V${at(endY - corner)}Q${at(x, endY, x + corner, endY)}H${at(endX)}`;
}

export function trunk(you: Box, branch: Box, twoSided: boolean): string {
  if (!twoSided) return elbow(center(you), you.bottom, branch.left, middle(branch));
  const [x, y] = [center(you), middle(you)];
  const endX = branch.left > x ? branch.left : branch.right;
  const endY = middle(branch);
  const across = endX - x;
  return `M${at(x, y)}C${at(x + across * 0.55, y)} ${at(x + across * 0.4, endY)} ${at(endX, endY)}`;
}

export function twig(branch: Box, stem: Stem, twoSided: boolean): string {
  if (!twoSided) return elbow(branch.left + 18, branch.bottom, stem.start, stem.y);
  const x = stem.start > branch.left ? branch.right : branch.left;
  const half = (x + stem.start) / 2;
  return `M${at(x, middle(branch))}C${at(half, middle(branch))} ${at(half, stem.y)} ${at(stem.start, stem.y)}`;
}

// level at both ends
function curve(from: Point, to: Point): string {
  const half = (from.x + to.x) / 2;
  return `C${at(half, from.y)} ${at(half, to.y)} ${at(to.x, to.y)}`;
}

// whether that curve comes within 6px of the "You" circle
function touches(from: Point, to: Point, you: Box): boolean {
  const half = (from.x + to.x) / 2;
  for (let t = 0; t <= 1; t += 0.05) {
    const x = from.x * (1 - t) ** 3 + 3 * half * t * (1 - t) + to.x * t ** 3;
    const y = from.y + (to.y - from.y) * t * t * (3 - 2 * t);
    if (Math.hypot(x - center(you), y - middle(you)) < (you.right - you.left) / 2 + 6) return true;
  }
  return false;
}

// how a connection gets past the button of the theme's own branch: under it, or straight on when
// the theme is above or below it
function past({ start, end, y, branch }: Stem): { outer: Point; inner: Point } {
  const level = y < branch.top - 5 || y > branch.bottom + 5 ? y : branch.bottom + 5;
  const [outer, inner] = end > start ? [branch.right, branch.left] : [branch.left, branch.right];
  return { outer: { x: outer, y: level }, inner: { x: inner, y: level } };
}

// A connection between two themes. On the same side it goes around the outer ends of the
// themes between them, so it never crosses their names. top is the middle of the line
export function arc(from: Stem, to: Stem, stems: Stem[], you: Box, width: number): { path: string; top: Point } {
  const side = Math.sign(from.end - from.start);
  const y = (from.y + to.y) / 2;
  if (side !== Math.sign(to.end - to.start)) {
    const [leave, arrive] = [past(from), past(to)];
    const top = { x: center(you), y: (leave.inner.y + arrive.inner.y) / 2 };
    let across = curve(leave.inner, arrive.inner);
    if (touches(leave.inner, arrive.inner, you)) {
      top.y = you.bottom + 10;
      const [near, far] = from.start < to.start ? [you.left, you.right] : [you.right, you.left];
      across = `${curve(leave.inner, { x: near, y: top.y })}H${at(far)}${curve({ x: far, y: top.y }, arrive.inner)}`;
    }
    return {
      path: [
        `M${at(from.start, from.y)}`,
        curve({ x: from.start, y: from.y }, leave.outer),
        `H${at(leave.inner.x)}`,
        across,
        `H${at(arrive.outer.x)}`,
        curve(arrive.outer, { x: to.start, y: to.y }),
      ].join(""),
      top,
    };
  }
  const [first, last] = [Math.min(from.y, to.y), Math.max(from.y, to.y)];
  const between = stems.filter((s) => Math.sign(s.end - s.start) === side && s.y >= first && s.y <= last);
  const outermost = Math.max(...between.map((s) => s.end * side));
  const x = Math.min(Math.max((outermost + 14 + (last - first) / 25) * side, 6), width - 6);
  const bend = (8 * x - from.end - to.end) / 6;
  return {
    path: `M${at(from.end, from.y)}C${at(bend, from.y)} ${at(bend, to.y)} ${at(to.end, to.y)}`,
    top: { x, y },
  };
}

// The words on a connection go where they cover no button: clear of "You" with branches on both
// sides, and otherwise in the free space beside a branch the line goes past
export function wordsAt(top: Point, from: Stem, to: Stem, you: Box, branches: Box[], width: number): Point {
  const twoSided = branches.some((box) => box.right < you.left);
  if (twoSided) {
    const clear = (you.bottom - you.top) / 2 + 24;
    const covers = Math.abs(top.x - center(you)) < 60 && Math.abs(top.y - middle(you)) < clear;
    return covers ? { x: top.x, y: middle(you) + clear } : top;
  }
  const [first, last] = [Math.min(from.y, to.y), Math.max(from.y, to.y)];
  const free = branches.filter((box) => box.top > first && box.bottom < last && box.right < width - 110);
  const near = free.map(middle).sort((a, b) => Math.abs(a - top.y) - Math.abs(b - top.y))[0];
  return { x: top.x, y: near ?? top.y };
}

// whether words there would lie on the name of a theme. They take up to 104 by 36 pixels
export function covers({ x, y }: Point, names: Box[], width: number): boolean {
  const middleX = Math.min(Math.max(x, 52), width - 52);
  return names.some(
    ({ left, right, top, bottom }) =>
      left < middleX + 52 && right > middleX - 52 && top < y + 18 && bottom > y - 18,
  );
}
