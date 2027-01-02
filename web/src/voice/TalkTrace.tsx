import { useEffect, useRef, useState } from "react";
import type { Talk } from "./useTalk";

// The drawing is as wide as the widest place for it and shows its right end in a narrower one.
const WIDTH = 760;
const HEIGHT = 92;
// where the newest sound is drawn
const HEAD = WIDTH - 7;
const TOP = 7;
const DEEPEST = 52;
// how far one of the 20 levels a second moves the ground to the left
const STEP = 2.2;
// how far under the line the tints of the ground begin and end, the strongest first
const BANDS = [0, 6, 13, 21, 31];

/** The line above the answer. While the person talks, how loud they are is drawn under it. */
export function TalkTrace({ talk }: { talk: Talk }) {
  const { state, levels } = talk;
  const ground = useRef<SVGGElement>(null);
  const line = useRef<SVGPathElement>(null);
  const dot = useRef<SVGCircleElement>(null);
  const reduced = useReducedMotion();
  const isOn = state === "listening";

  useEffect(() => {
    if (!isOn || reduced) return;
    const depths: number[] = [];
    let head = 0;
    let before = performance.now();
    let next = requestAnimationFrame(function draw(now) {
      next = requestAnimationFrame(draw);
      // 30 pictures a second look the same here and take half the work
      if (now - before < 30) return;
      const all = levels();
      while (depths.length < all.length) depths.push(follow(depths.at(-1) ?? 0, all[depths.length]));
      // the levels come in small groups, and the ground moves evenly
      head = Math.min(depths.length, Math.max(depths.length - 4, head + (now - before) / 50));
      before = now;
      const drawn = trace(depths, head);
      line.current?.setAttribute("d", drawn.line);
      drawn.bands.forEach((band, i) => ground.current?.children[i].setAttribute("d", band));
      dot.current?.setAttribute("cy", String(drawn.y));
    });
    return () => cancelAnimationFrame(next);
  }, [isOn, reduced, levels]);

  const isOpen = (isOn || state === "finishing") && !reduced;
  return (
    <div className="talk-trace" data-state={state} data-open={isOpen} aria-hidden="true">
      {isOpen ? (
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} height={HEIGHT} preserveAspectRatio="xMaxYMin slice">
          <g ref={ground}>
            {BANDS.slice(1).map((band) => (
              <path key={band} />
            ))}
          </g>
          <path ref={line} className="trace-line" d={`M0 ${TOP}H${HEAD}`} />
          {isOn && <circle ref={dot} cx={HEAD} cy={TOP} r="5" />}
        </svg>
      ) : (
        isOn && <Level levels={levels} />
      )}
    </div>
  );
}

// Soft over about a fifth of a second. Squared, so that quiet sound stays near the surface and
// loud words stand out.
function follow(depth: number, level: number): number {
  return depth + (level ** 2 - depth) * 0.4;
}

/** The line, and the tints of the ground under it. */
export function trace(depths: number[], head: number) {
  const at = (i: number) => depths[Math.min(depths.length - 1, i)] ?? 0;
  const whole = Math.floor(head);
  const now = at(Math.max(0, whole - 1)) * (1 - head + whole) + at(whole) * (head - whole);
  // from the newest to the oldest that is still in the drawing
  const points = [{ x: HEAD, depth: now, age: whole }];
  for (let i = whole - 1; i >= 0 && points[points.length - 1].x > 0; i--) {
    points.push({ x: HEAD - (head - i) * STEP, depth: at(i), age: i });
  }
  const edge = (under: number) =>
    points.map(({ x, depth, age }) => {
      // the ground starts thin, and its deeper parts are flatter than the line above them
      const y = TOP + depth * DEEPEST * (1 - under / 90) + under * Math.min(1, age / 16);
      return `${x.toFixed(1)} ${y.toFixed(1)}`;
    });
  const edges = BANDS.map(edge);
  const start = points[points.length - 1].x;
  return {
    y: (TOP + now * DEEPEST).toFixed(1),
    line: `M${edges[0].join("L")}${start > 0 ? `L${(start - 8).toFixed(1)} ${TOP}H0` : ""}`,
    bands: edges.slice(1).map((lower, i) => `M${edges[i].join("L")}L${[...lower].reverse().join("L")}Z`),
  };
}

/** For people who asked for less motion: a bar that is set four times a second and does not move on its own. */
function Level({ levels }: { levels: () => number[] }) {
  const [level, setLevel] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setLevel(Math.max(0, ...levels().slice(-5))), 250);
    return () => clearInterval(timer);
  }, [levels]);
  return <span className="talk-level" style={{ width: `${Math.round(level * 100)}%` }} />;
}

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() => query()?.matches ?? false);
  useEffect(() => {
    const change = (event: MediaQueryListEvent) => setReduced(event.matches);
    const list = query();
    list?.addEventListener("change", change);
    return () => list?.removeEventListener("change", change);
  }, []);
  return reduced;
}

const query = () => window.matchMedia?.("(prefers-reduced-motion: reduce)");
