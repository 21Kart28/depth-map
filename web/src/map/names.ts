// Names on the map: how they break into lines, and the boxes they fill
export type Point = [x: number, y: number];
export type Box = { x: number; y: number; width: number; height: number };
export type Measure = (text: string, size: number, weight: number) => number;

export const overlap = (a: Box, b: Box, room = 0) =>
  a.x < b.x + b.width + room &&
  b.x < a.x + a.width + room &&
  a.y < b.y + b.height + room &&
  b.y < a.y + a.height + room;

// As few lines as fit, and then broken so that the longest is as short as it can be: no line is left
// with one small word
export function wrap(text: string, limit: number, measure: (text: string) => number): string[] {
  const words = text.split(" ");
  for (let count = 1; count < words.length; count++) {
    const [width, lines] = broken(words, count, measure);
    if (width <= limit) return lines;
  }
  return words;
}

function broken(words: string[], count: number, measure: (text: string) => number): [number, string[]] {
  if (count === 1) return [measure(words.join(" ")), [words.join(" ")]];
  let best: [number, string[]] = [Infinity, []];
  for (let end = 1; end <= words.length - count + 1; end++) {
    const first = words.slice(0, end).join(" ");
    const [width, lines] = broken(words.slice(end), count - 1, measure);
    const widest = Math.max(measure(first), width);
    if (widest < best[0]) best = [widest, [first, ...lines]];
  }
  return best;
}
