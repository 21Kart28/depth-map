import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState } from "react";
import type { Branch, MapLink, MapTheme, Moment } from "./api";
import { Bead } from "./Bead";
import { type Kind, answers, day, isRecurring, kindOf, marked } from "./kinds";
import { type Box, type Stem, arc, covers, trunk, twig, wordsAt } from "./lines";

export type Row = { branch: Branch; themes: MapTheme[]; folded: number; foldable: boolean; open: boolean };

// kept: drawn by the person. Otherwise the two were only mentioned together
export type Tie = { source: string; target: string; label?: string; kept: boolean; faded: boolean };

type Props = {
  rows: Row[];
  ties: Tie[];
  // the answers up to the chosen date, by entry id
  shown: Map<string, Moment>;
  yours: Set<string>;
  asOf: string;
  picked: string | null;
  only: Kind | null;
  // the themes that have nothing to do with the one that is picked, or with the filter
  dim: Set<string>;
  readOnly: boolean;
  onTheme: (id: string) => void;
  onBranch: (id: string) => void;
};

// the shared Map has ids of its own, because it can be on the page with the person's own Map
export const themeButton = (id: string, shared = false) => `${shared ? "shared-" : ""}theme-${id}`;
export const branchButton = (id: string, shared = false) => `${shared ? "shared-" : ""}branch-${id}`;
export const tieKey = (link: Pick<MapLink, "source" | "target">) => `${link.source} ${link.target}`;

export function MindMap(props: Props) {
  const { rows, shown, picked, only, dim } = props;
  // half on each side, always the same half, so a branch never changes sides
  const half = Math.ceil(rows.length / 2);

  return (
    <div className="tree">
      <Lines {...props} />
      <p className="you">{props.readOnly ? "Person" : "You"}</p>
      {[rows.slice(0, half), rows.slice(half)].map((side, n) => (
        <ul key={n} className={n === 0 ? "side right" : "side left"}>
          {side.map((row) => (
            <li key={row.branch.id} className="branch">
              <BranchButton
                row={row}
                shown={shown}
                quiet={(picked ?? only) !== null && row.themes.every((theme) => dim.has(theme.id))}
                readOnly={props.readOnly}
                onPress={() => props.onBranch(row.branch.id)}
              />
              <ul>
                {row.themes.map((theme) => (
                  <ThemeNode key={theme.id} theme={theme} {...props} />
                ))}
              </ul>
            </li>
          ))}
        </ul>
      ))}
    </div>
  );
}

function BranchButton(props: {
  row: Row;
  shown: Map<string, Moment>;
  quiet: boolean;
  readOnly: boolean;
  onPress: () => void;
}) {
  const { row, shown, quiet, onPress } = props;
  const { branch, folded, foldable, open } = row;
  const count = row.themes.filter((theme) => theme.entry_ids.some((id) => shown.has(id))).length + folded;
  // starts with the words on the button, for someone who says them to press it
  const name = folded ? `${branch.label} +${folded} folded` : branch.label;
  return (
    <button
      type="button"
      id={branchButton(branch.id, props.readOnly)}
      className={quiet || !count ? "pill quiet" : "pill"}
      aria-label={`${name}, ${count === 1 ? "1 theme" : `${count} themes`}`}
      aria-expanded={foldable ? open : undefined}
      onClick={onPress}
    >
      {branch.label}
      {foldable && !open && (
        // it keeps its place at 0, so nothing moves when the date does
        <span className="folded" style={{ visibility: folded ? undefined : "hidden" }}>
          +{folded}
        </span>
      )}
    </button>
  );
}

function ThemeNode(props: { theme: MapTheme } & Props) {
  const { theme, shown, yours, asOf, picked, only, dim, readOnly, onTheme } = props;
  const ids = theme.entry_ids.filter((id) => shown.has(id));
  const own = ids.filter((id) => yours.has(id)).length;
  return (
    // a theme that has not come up yet keeps its place, so nothing moves when the date does
    <li style={{ visibility: ids.length ? undefined : "hidden" }}>
      <button
        type="button"
        id={themeButton(theme.id, readOnly)}
        className={`theme${dim.has(theme.id) ? " faded" : ""}${isRecurring(theme, asOf) ? " recurring" : ""}`}
        aria-label={`${theme.label}, ${answers(ids.length)}${own ? `, ${own} of them yours` : ""}: ${marked(theme, ids)}`}
        aria-pressed={picked === theme.id}
        onClick={() => onTheme(theme.id)}
      >
        {theme.label}
        <span className="beads">
          {ids.map((id) => {
            const kind = kindOf(theme, id);
            const date = day(shown.get(id)!.created_at);
            return (
              <span
                key={id}
                title={yours.has(id) ? `${date}, your answer` : date}
                className={`${yours.has(id) ? "yours" : ""}${only && kind !== only ? " faded" : ""}`}
              >
                <Bead kind={kind} />
              </span>
            );
          })}
        </span>
      </button>
    </li>
  );
}

type Drawing = {
  trunks: string[];
  twigs: { id: string; path: string; className: string }[];
  // no words where they would cover a name; the panel has them too
  arcs: { tie: Tie; path: string; words: { x: number; y: number } | null }[];
};

// The browser lays out the names and the dots; the lines are drawn between where they ended up
function Lines({ rows, ties, shown, asOf, dim, picked, readOnly }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const [drawing, setDrawing] = useState<Drawing>({ trunks: [], twigs: [], arcs: [] });

  function measure(): Drawing {
    const tree = svg.current!.parentElement!;
    const frame = tree.getBoundingClientRect();
    const box = (element: Element) => {
      const { left, right, top, bottom } = element.getBoundingClientRect();
      return {
        left: left - frame.left,
        right: right - frame.left,
        top: top - frame.top,
        bottom: bottom - frame.top,
      };
    };
    const you = box(tree.querySelector(".you")!);
    const twoSided = box(tree.querySelector(".left")!).right <= you.left;
    const stems = new Map<string, Stem>();
    const pills: Box[] = [];
    const names: Box[] = [];
    const next: Drawing = { trunks: [], twigs: [], arcs: [] };
    for (const { branch, themes } of rows) {
      const pill = box(document.getElementById(branchButton(branch.id, readOnly))!);
      pills.push(pill);
      next.trunks.push(trunk(you, pill, twoSided));
      for (const theme of themes.filter((item) => item.entry_ids.some((id) => shown.has(id)))) {
        const button = document.getElementById(themeButton(theme.id, readOnly))!;
        names.push(box(button));
        const beads = box(button.querySelector(".beads")!);
        const y = (beads.top + beads.bottom) / 2;
        const outward = !twoSided || pill.left > you.left;
        const [start, end] = outward ? [beads.left, beads.right] : [beads.right, beads.left];
        const stem = { start, end, y, branch: pill };
        stems.set(theme.id, stem);
        next.twigs.push({
          id: theme.id,
          path: twig(pill, stem, twoSided),
          className: `twig${isRecurring(theme, asOf) ? " recurring" : ""}${dim.has(theme.id) ? " faded" : ""}`,
        });
      }
    }
    for (const tie of ties) {
      const [from, to] = [stems.get(tie.source), stems.get(tie.target)];
      if (!from || !to) continue;
      const { path, top } = arc(from, to, [...stems.values()], you, frame.width);
      const words = wordsAt(top, from, to, you, pills, frame.width);
      next.arcs.push({ tie, path, words: covers(words, names, frame.width) ? null : words });
    }
    return next;
  }

  const draw = useEffectEvent(() => {
    const next = measure();
    setDrawing((now) => (JSON.stringify(now) === JSON.stringify(next) ? now : next));
  });

  useLayoutEffect(() => draw());

  useEffect(() => {
    // a font that arrives late changes how long the names are
    document.fonts?.ready.then(() => svg.current && draw());
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => draw());
    const tree = svg.current!.parentElement!;
    for (const element of [tree, ...tree.querySelectorAll(".side")]) observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return (
    <>
      <svg className="lines" aria-hidden="true" ref={svg}>
        <defs>
          <marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto">
            <path d="M1 1L7 4L1 7" />
          </marker>
        </defs>
        {drawing.trunks.map((path, n) => (
          <path key={n} d={path} className="trunk" />
        ))}
        {drawing.twigs.map(({ id, path, className }) => (
          <path key={id} d={path} className={className} />
        ))}
        {drawing.arcs.map(({ tie, path }) => (
          <path
            key={`${tieKey(tie)} ${tie.kept}`}
            d={path}
            className={`arc${tie.kept ? " kept" : ""}${tie.faded ? " faded" : ""}`}
            markerEnd={tie.kept ? "url(#arrow)" : undefined}
          />
        ))}
      </svg>
      {drawing.arcs
        .filter(({ tie }) => picked && tie.kept && !tie.faded)
        .map(
          ({ tie, words }) =>
            words && (
              <span
                key={tieKey(tie)}
                className="words"
                aria-hidden="true"
                style={{ top: words.y, left: `clamp(3.25rem, ${words.x}px, calc(100% - 3.25rem))` }}
              >
                {tie.label}
              </span>
            ),
        )}
    </>
  );
}
