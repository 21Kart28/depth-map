import "./therapist.css";
import { type FormEvent, useRef, useState } from "react";
import type { ClientPage } from "../api";
import { day, dayAndYear } from "../kinds";
import { PersonMap } from "../map/PersonMap";
import { PickingContext } from "./Answer";
import { AnswersTab, type Filter, answersFor } from "./AnswersTab";
import { Brief, freshOn } from "./Brief";
import { useLostFocus } from "./useLostFocus";
import { more } from "./words";

export const TABS = [
  { id: "brief", name: "Brief" },
  { id: "map", name: "Map" },
  { id: "answers", name: "Answers" },
] as const;
export type Tab = (typeof TABS)[number]["id"];

export type Dates = Pick<ClientPage, "last_session_on" | "next_session_on">;

type Props = {
  page: ClientPage;
  tab: Tab;
  onTab: (tab: Tab) => void;
  onSession?: (dates: Dates) => Promise<void>;
  onAgreed?: (text: string | null) => Promise<void>;
  onEnd?: () => Promise<void>;
  // the client looks at the page as the therapist gets it
  readOnly?: boolean;
};

// what a therapist has of one client: a brief before the session, the map, and every shared answer
export function ClientPageView({ page, tab, onTab, onSession, onAgreed, onEnd, readOnly = false }: Props) {
  // the theme that is open when the map opens, and which answers are listed
  const [theme, setTheme] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [hasDates, setDates] = useState(false);
  const [picked, setPicked] = useState<Set<string> | null>(null);
  const [said, setSaid] = useState("");
  const title = useRef<HTMLHeadingElement>(null);
  const edit = useRef<HTMLButtonElement>(null);
  const tools = useRef<HTMLParagraphElement>(null);
  const { name, brief } = page;

  useLostFocus(tab, () => title.current);
  useLostFocus(hasDates, () => edit.current);
  useLostFocus(picked !== null, () => tools.current?.querySelector("button"));

  // from the list of tabs: nothing of what was opened before
  function goTo(next: Tab) {
    setTheme(null);
    setFilter("all");
    show(next);
  }

  function show(next: Tab) {
    setPicked(null);
    setSaid("");
    onTab(next);
    window.scrollTo(0, 0);
  }

  function toTheme(id: string | null) {
    setTheme(id);
    show("map");
  }

  function toAnswers(next: Filter) {
    setFilter(next);
    show("answers");
  }

  // the new answers that can be seen, each with its tick. One that is out of sight is never copied
  function newHere() {
    const here = tab === "brief" ? freshOn(page).shown : answersFor(page, filter);
    return here.map((answer) => answer.id).filter((id) => brief.since && brief.new.includes(id));
  }

  function tick(id: string) {
    const next = new Set(picked);
    if (!next.delete(id)) next.add(id);
    setPicked(next);
  }

  async function copy() {
    const quotes = page.answers
      .filter((answer) => picked!.has(answer.id))
      .map((answer) => `${name}, ${dayAndYear(answer.created_at)}: "${answer.text}"`);
    try {
      await navigator.clipboard.writeText(quotes.join("\n\n"));
      setSaid(`Copied ${more(quotes.length, "quote")}.`);
      setPicked(null);
    } catch {
      setSaid("The browser did not allow copying. Select the text and copy it by hand.");
    }
  }

  const titles: Record<Tab, string> = {
    brief: `Before your session with ${name}`,
    map: `${name}'s map`,
    answers: `${name}'s answers`,
  };
  const hasAnswers = page.answers.length > 0;
  const range =
    brief.first_on && brief.last_on
      ? `${more(brief.total, "shared answer")}, ${day(brief.first_on)} to ${day(brief.last_on)}. `
      : "";

  return (
    <PickingContext value={picked && { ids: picked, onTick: tick }}>
      <div className="client-page" data-tab={tab} data-own={readOnly ? undefined : ""}>
        <header className="client-head">
          <div>
            <h1 id={readOnly ? undefined : "title"} ref={title} tabIndex={-1}>
              {titles[tab]}
            </h1>
            {tab === "brief" && !hasDates && (
              <p>
                {sessionWords(page)}{" "}
                {onSession && (
                  <button ref={edit} type="button" className="text edit" onClick={() => setDates(true)}>
                    Edit
                  </button>
                )}
              </p>
            )}
            {tab === "brief" && hasDates && (
              <DatesForm page={page} onSession={onSession!} onEnd={onEnd} onClose={() => setDates(false)} />
            )}
            {hasAnswers && (
              <p className="note">
                {tab !== "brief" && range}
                Only what {name} chose to share. There may be more. AI sorted the themes and can be
                wrong. {name} can correct them.
              </p>
            )}
          </div>
          <div className="client-actions">
            <nav className="switch client-tabs" aria-label={`${name}'s page`}>
              {TABS.map(({ id, name: label }) => (
                <button
                  key={id}
                  type="button"
                  aria-current={id === tab ? "page" : undefined}
                  onClick={() => goTo(id)}
                >
                  {label}
                </button>
              ))}
            </nav>
            {hasAnswers && tab !== "map" && !readOnly && (
              <p ref={tools} className="tools">
                {picked ? (
                  <>
                    <button type="button" className="outlined small" disabled={!picked.size} onClick={copy}>
                      Copy {more(picked.size, "quote")}
                    </button>
                    <button type="button" className="quiet small" onClick={() => setPicked(null)}>
                      Cancel
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      type="button"
                      className="quiet small"
                      onClick={() => {
                        setSaid("");
                        setPicked(new Set(newHere()));
                      }}
                    >
                      Copy quotes
                    </button>
                    <button type="button" className="quiet small" onClick={() => window.print()}>
                      Print
                    </button>
                  </>
                )}
              </p>
            )}
          </div>
          <p role="status" className="note said">
            {said}
          </p>
        </header>

        {!hasAnswers && tab !== "brief" ? (
          <p className="nothing">{name} has shared no answers yet.</p>
        ) : (
          <>
            {tab === "brief" && (
              <Brief
                page={page}
                onAgreed={onAgreed}
                onDates={onSession && (() => setDates(true))}
                toTheme={toTheme}
                toAnswers={toAnswers}
              />
            )}
            {tab === "map" && <PersonMap page={page} start={theme} />}
            {tab === "answers" && (
              <AnswersTab page={page} filter={filter} onFilter={setFilter} onTheme={toTheme} />
            )}
          </>
        )}
      </div>
    </PickingContext>
  );
}

function sessionWords({ last_session_on: last, next_session_on: next }: Dates): string {
  const words = [
    next ? `Next session ${day(next)}.` : "No next session entered.",
    last && `Last session ${day(last)}.`,
    (next || last) && (next && last ? "You entered both." : "You entered it."),
  ];
  return words.filter(Boolean).join(" ");
}

type DatesProps = {
  page: ClientPage;
  onSession: (dates: Dates) => Promise<void>;
  onEnd?: () => Promise<void>;
  onClose: () => void;
};

function DatesForm({ page, onSession, onEnd, onClose }: DatesProps) {
  const [error, setError] = useState("");
  const [isEnding, setEnding] = useState(false);
  const question = useRef<HTMLParagraphElement>(null);
  useLostFocus(isEnding, () => question.current);

  async function end() {
    try {
      await onEnd!();
    } catch (failure) {
      setError((failure as Error).message);
      setEnding(false);
    }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    const date = (name: string) => (typed.get(name) as string) || null;
    try {
      await onSession({ last_session_on: date("last"), next_session_on: date("next") });
      onClose();
    } catch (failure) {
      setError((failure as Error).message);
    }
  }

  return (
    <form className="inline-form dates" onSubmit={save}>
      <div>
        <label htmlFor="last">Last session</label>
        <input id="last" name="last" type="date" defaultValue={page.last_session_on ?? ""} autoFocus />
      </div>
      <div>
        <label htmlFor="next">Next session</label>
        <input id="next" name="next" type="date" defaultValue={page.next_session_on ?? ""} />
      </div>
      <div className="actions">
        <button type="submit" className="outlined small">
          Save
        </button>
        <button type="button" className="quiet small" onClick={onClose}>
          Cancel
        </button>
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {onEnd && !isEnding && (
        <p className="ends">
          <button type="button" className="text" onClick={() => setEnding(true)}>
            Stop getting answers
          </button>
        </p>
      )}
      {isEnding && (
        <div className="ends">
          <p ref={question} tabIndex={-1}>
            Tell {page.name} yourself first. You lose this page at once. {page.name} keeps every answer
            and reads that you no longer get them, with the date. To start again, send a new invitation.
          </p>
          <div className="actions">
            <button type="button" className="outlined small" onClick={end}>
              Stop getting answers
            </button>
            <button type="button" className="quiet small" onClick={() => setEnding(false)}>
              Keep getting answers
            </button>
          </div>
        </div>
      )}
    </form>
  );
}

