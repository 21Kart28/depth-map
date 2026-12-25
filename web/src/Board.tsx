import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { Branch, MapAction, MapResponse, MapTheme } from "./api";
import { Bead } from "./Bead";
import { KINDS, type Kind, answers, day, kindOf, marked, togetherWith } from "./kinds";
import { PeopleLens, PullsLens } from "./Lenses";
import { MindMap, type Row, type Tie, branchButton, themeButton } from "./MindMap";
import { PanelHead, ThemePanel } from "./ThemePanel";

const LENSES = ["Map", "With people", "Stay or change"] as const;
const ADDED: Branch = {
  id: "added",
  label: "Added by hand",
  covers: "Themes a person added that the codebook does not have.",
};

type Selection = { type: "theme" | "branch"; id: string };

export function Board({ map, onAction }: { map: MapResponse; onAction: (action: MapAction) => void }) {
  const [lens, setLens] = useState<(typeof LENSES)[number]>(LENSES[0]);
  const [asList, setAsList] = useState(false);
  const [selected, setSelected] = useState<Selection | null>(null);
  const [only, setOnly] = useState<Kind | null>(null);
  const [opened, setOpened] = useState<Set<string> | null>(null);
  const [removed, setRemoved] = useState<MapTheme | null>(null);
  // how many answers are on the Map; null follows the newest one
  const [until, setUntil] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const putBack = useRef<HTMLButtonElement>(null);
  const canvas = useRef<HTMLDivElement>(null);
  const beforeDrag = useRef<number | null>(null);

  const count = Math.min(until ?? map.moments.length, map.moments.length);
  const moments = map.moments.slice(0, count);
  const shown = new Map(moments.map((moment) => [moment.entry_id, moment]));
  const asOf = moments.at(-1)?.created_at ?? "";

  const branchOf = (theme: MapTheme) => theme.branch ?? ADDED.id;
  const isOnMap = (theme: MapTheme) => theme.entry_ids.some((id) => shown.has(id));
  const themes = [...map.themes, ...map.emerging];
  const branches = themes.some((theme) => !theme.branch) ? [...map.branches, ADDED] : map.branches;

  // folded, a branch shows what keeps coming back, what a person added or connected, and what is
  // picked or filtered for. Before anything has come back there is little to show, so every
  // branch starts open
  const linked = new Set(map.links.flatMap((link) => [link.source, link.target]));
  const stays = (theme: MapTheme) =>
    theme.recurring_since !== null || theme.source === "clinician" || linked.has(theme.id);
  const matches = (theme: MapTheme) => theme.entry_ids.some((id) => kindOf(theme, id) === only);
  const open = opened ?? new Set(themes.some(stays) ? [] : branches.map((branch) => branch.id));
  const rows: Row[] = branches.map((branch) => {
    const here = themes.filter((theme) => branchOf(theme) === branch.id);
    const drawn = here.filter(
      (theme) => open.has(branch.id) || stays(theme) || matches(theme) || theme.id === selected?.id,
    );
    return {
      branch,
      themes: drawn,
      folded: here.filter((theme) => isOnMap(theme) && !drawn.includes(theme)).length,
      foldable: here.some((theme) => !stays(theme)),
      open: open.has(branch.id),
    };
  });

  const theme = selected?.type === "theme" ? themes.find((item) => item.id === selected.id && isOnMap(item)) : undefined;
  const branch = selected?.type === "branch" ? branches.find((item) => item.id === selected.id) : undefined;
  const emptyBranch =
    branch !== undefined && !themes.some((item) => branchOf(item) === branch.id && isOnMap(item));

  const together = theme ? togetherWith(theme, shown).map((other) => other.id) : [];
  const ofPicked = map.links.filter((link) => link.source === theme?.id || link.target === theme?.id);
  const near = new Set([theme?.id, ...together, ...ofPicked.flatMap((link) => [link.source, link.target])]);
  const isDim = (item: MapTheme) => {
    if (theme) return !near.has(item.id);
    return only !== null && !item.entry_ids.some((id) => shown.has(id) && kindOf(item, id) === only);
  };
  const dim = new Set(themes.filter(isDim).map((item) => item.id));
  const ties: Tie[] = [
    ...map.links.map((link) => ({
      ...link,
      kept: true,
      faded: theme ? !ofPicked.includes(link) : dim.has(link.source) || dim.has(link.target),
    })),
    ...together.map((id) => ({ source: theme!.id, target: id, kept: false, faded: false })),
  ];

  const showFirst = (number: number) => setUntil(number < map.moments.length ? number : null);

  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      if (count >= map.moments.length) setPlaying(false);
      else showFirst(count + 1);
    }, 450);
    return () => clearTimeout(timer);
  }, [playing, count, map.moments.length]);

  function pickTheme(id: string) {
    // the panel has to be there before it can take the focus
    flushSync(() => setSelected({ type: "theme", id }));
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ block: "nearest" });
    // on a phone the panel covers the lower part of the map
    document.getElementById(themeButton(id))?.scrollIntoView({ block: "nearest" });
  }

  function pickBranch(id: string) {
    const next = new Set(open);
    if (!next.delete(id)) next.add(id);
    flushSync(() => {
      setOpened(next);
      setSelected({ type: "branch", id });
    });
    document.getElementById(branchButton(id))?.scrollIntoView({ block: "nearest" });
  }

  function close() {
    flushSync(() => setSelected(null));
    const button =
      (theme && document.getElementById(themeButton(theme.id))) ??
      document.getElementById(branchButton(theme ? branchOf(theme) : selected!.id));
    button?.focus({ preventScroll: true });
    button?.scrollIntoView({ block: "nearest" });
  }

  function act(action: MapAction) {
    flushSync(() => {
      if (action.action === "retire") {
        setRemoved(theme!);
        setSelected(null);
      }
      onAction(action);
    });
    // these take away the button that was used, and the focus with it
    if (action.action === "retire") putBack.current?.focus();
    if (action.action === "rename" || action.action === "unlink") heading.current?.focus();
  }

  const onEscape = (event: KeyboardEvent) => event.key === "Escape" && selected && close();

  return (
    <div onKeyDown={onEscape}>
      <div className="tabs" role="group" aria-label="View">
        {LENSES.map((name) => (
          <button key={name} type="button" aria-pressed={lens === name} onClick={() => setLens(name)}>
            {name}
          </button>
        ))}
      </div>

      {map.moments.length > 1 && (
        <div className="until">
          <button
            type="button"
            className="chip"
            onClick={() => {
              if (!playing && count >= map.moments.length) showFirst(1);
              setPlaying(!playing);
            }}
          >
            {playing ? "Pause" : "Replay"}
          </button>
          <input
            type="range"
            aria-label="Show the Map as of"
            aria-valuetext={`${day(asOf)}, ${answers(count)}`}
            min={1}
            max={map.moments.length}
            value={count}
            onChange={(event) => {
              setPlaying(false);
              showFirst(Number(event.target.value));
            }}
            // a finger that starts here to scroll the page moves the slider first
            onPointerDown={() => (beforeDrag.current = until)}
            onPointerCancel={() => setUntil(beforeDrag.current)}
          />
          <span className="as-of" aria-hidden="true">
            {day(asOf)}
            <span>, {answers(count)}</span>
          </span>
        </div>
      )}

      {lens === "With people" && <PeopleLens moments={moments} />}
      {lens === "Stay or change" && <PullsLens moments={moments} />}
      {lens === "Map" && (
        <>
          <div className="controls">
            <div className="chips" role="group" aria-label="Show only">
              {KINDS.map(({ kind, label }) => (
                <button
                  key={kind}
                  type="button"
                  className={`chip ${kind}`}
                  aria-pressed={only === kind}
                  onClick={() => setOnly(only === kind ? null : kind)}
                >
                  <Bead kind={kind} />
                  {label}
                </button>
              ))}
            </div>
            <div>
              {!asList && rows.some((row) => row.foldable) && (
                <button
                  type="button"
                  className="text"
                  onClick={() => setOpened(new Set(open.size ? [] : branches.map((item) => item.id)))}
                >
                  {open.size ? "Fold" : "Open all"}
                </button>
              )}
              <button type="button" className="text" onClick={() => setAsList(!asList)}>
                {asList ? "Show as a map" : "Show as a list"}
              </button>
            </div>
          </div>
          {removed && !themes.some((item) => item.id === removed.id) && (
            <p role="status" className="removed">
              {removed.label} is off the Map.{" "}
              <button
                type="button"
                className="text"
                ref={putBack}
                onClick={() => {
                  onAction({ action: "add", theme_id: removed.id });
                  setRemoved(null);
                  canvas.current?.focus({ preventScroll: true });
                }}
              >
                Put it back
              </button>
            </p>
          )}
          <details className="how">
            <summary>How to read this map</summary>
            <HowToRead />
          </details>
          <div className={theme || emptyBranch ? "board has-pick" : "board"}>
            <div className="canvas" ref={canvas} tabIndex={-1}>
              {asList ? (
                <ThemeList
                  branches={branches}
                  themes={themes.filter((item) => isOnMap(item) && (only === null || !isDim(item)))}
                  branchOf={branchOf}
                  isShown={(id) => shown.has(id)}
                  onTheme={pickTheme}
                />
              ) : (
                <MindMap
                  rows={rows}
                  ties={ties}
                  shown={shown}
                  asOf={asOf}
                  picked={theme?.id ?? null}
                  only={only}
                  dim={dim}
                  onTheme={pickTheme}
                  onBranch={pickBranch}
                />
              )}
            </div>
            {/* the key makes it a new panel, scrolled to its top, for each theme */}
            <aside key={selected?.id} className="detail" aria-label="Details">
              {theme && (
                <ThemePanel
                  map={map}
                  theme={theme}
                  shown={shown}
                  asOf={asOf}
                  heading={heading}
                  onSelect={pickTheme}
                  onAction={act}
                  onClose={close}
                />
              )}
              {branch && (
                <>
                  <PanelHead title={branch.label} onClose={close} />
                  <p>{branch.covers}</p>
                  {emptyBranch && (
                    <p>No answer has been sorted here yet. That can just mean no question asked.</p>
                  )}
                </>
              )}
              {!theme && !branch && (
                <>
                  <h3>How to read it</h3>
                  <HowToRead />
                </>
              )}
            </aside>
          </div>
        </>
      )}
    </div>
  );
}

function HowToRead() {
  return (
    <>
      <p>Each dot is one answer, oldest on the left. Pick a theme to read its answers.</p>
      <p>
        Solid line: it keeps coming back, in at least 3 answers over at least 14 days, where an
        answer and its follow-ups count as one. Dashed line: not yet.
      </p>
      <p>+2 on a branch: two more themes that have not come back yet. Pick the branch to see them.</p>
      <p>
        Empty dot: you have not said what the theme did for you that time. The same thing can help
        one week and get in the way the next.
      </p>
      <p>Arrow: a connection you drew. Dashed curve: the two were in the same answers.</p>
    </>
  );
}

function ThemeList(props: {
  branches: Branch[];
  themes: MapTheme[];
  branchOf: (theme: MapTheme) => string;
  isShown: (entryId: string) => boolean;
  onTheme: (id: string) => void;
}) {
  return (
    <ul className="as-list">
      {props.branches.map((branch) => (
        <li key={branch.id}>
          <h3>{branch.label}</h3>
          <ul>
            {props.themes
              .filter((theme) => props.branchOf(theme) === branch.id)
              .map((theme) => {
                const ids = theme.entry_ids.filter(props.isShown);
                return (
                  <li key={theme.id}>
                    <button
                      type="button"
                      className="text"
                      id={themeButton(theme.id)}
                      onClick={() => props.onTheme(theme.id)}
                    >
                      {theme.label}
                    </button>
                    : {answers(ids.length)} ({marked(theme, ids)})
                  </li>
                );
              })}
          </ul>
        </li>
      ))}
    </ul>
  );
}
