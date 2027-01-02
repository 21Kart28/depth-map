import { useEffect, useRef } from "react";
import type { ClientPage, PageAnswer } from "../api";
import { day } from "../kinds";
import { Answer } from "./Answer";
import { more } from "./words";

// "all", "people", "change", "different", or the id of a theme
export type Filter = string;

const FILTERS = [
  { id: "all", name: "All" },
  { id: "people", name: "Relationships" },
  { id: "change", name: "Change" },
  { id: "different", name: "Helped, or went differently" },
];

type Props = {
  page: ClientPage;
  filter: Filter;
  onFilter: (filter: Filter) => void;
  onTheme: (id: string) => void;
};

const KEEPS: Record<string, (answer: PageAnswer, page: ClientPage) => boolean> = {
  all: () => true,
  people: (answer) => answer.moment !== null,
  change: (answer) => Boolean(answer.change || answer.sustain),
  different: (answer, page) => page.brief.different.some((one) => one.answer === answer.id),
};

// the answers that a filter leaves, the newest first
export function answersFor(page: ClientPage, filter: Filter): PageAnswer[] {
  const keeps = KEEPS[filter] ?? ((answer: PageAnswer) => answer.themes.includes(filter));
  return page.answers.filter((answer) => keeps(answer, page)).reverse();
}

// every shared answer, newest first, and the same answers from one side at a time
export function AnswersTab({ page, filter, onFilter, onTheme }: Props) {
  const { brief } = page;
  const isTheme = !(filter in KEEPS);
  const found = answersFor(page, filter);
  const fresh = new Set(brief.since ? brief.new : []);
  const list = useRef<HTMLOListElement>(null);

  // the button that was used in the brief is gone
  useEffect(() => list.current?.focus({ preventScroll: true }), [filter]);

  const themes = [...page.themes].sort((a, b) => a.label.localeCompare(b.label));
  return (
    <div className="answers-tab">
      <div className="filters">
        <div role="group" aria-label="Which answers">
          {FILTERS.map(({ id, name }) => (
            <button
              key={id}
              type="button"
              className="map-row"
              aria-pressed={filter === id}
              onClick={() => onFilter(id)}
            >
              {name} <span className="note">{answersFor(page, id).length}</span>
            </button>
          ))}
        </div>
        <select
          aria-label="Answers with a theme"
          value={isTheme ? filter : ""}
          onChange={(event) => onFilter(event.target.value || "all")}
        >
          <option value="">By theme</option>
          {themes.map((theme) => (
            <option key={theme.id} value={theme.id}>
              {theme.label}
            </option>
          ))}
        </select>
      </div>
      <div className="answers-words">
      <p className="note" role="status">
        {filter !== "all" && `${found.length} of ${more(page.answers.length, "shared answer")}`}
      </p>
      {found.length === 0 && <p className="nothing">{NOTHING[filter] ?? "No shared answers with this theme."}</p>}
      <ol className="answers-list" ref={list} tabIndex={-1}>
        {found.map((answer) => (
          <li key={answer.id} id={`shared-${answer.id}`}>
            <p className="asked">{answer.question}</p>
            <Answer page={page} answer={answer} isNew={fresh.has(answer.id)} onTheme={onTheme} />
            {filter === "people" && <Moment page={page} answer={answer} />}
            {filter === "change" && <Change answer={answer} />}
          </li>
        ))}
      </ol>
      </div>
    </div>
  );
}

const NOTHING: Record<string, string> = {
  all: "No shared answers yet.",
  people: "No shared answer is about a moment with another person.",
  change: "No shared answer speaks for or against a change.",
  different: "Nothing was marked as helped, and no theme went differently.",
};

function Moment({ page, answer }: { page: ClientPage; answer: PageAnswer }) {
  const { wish, response_of_other, response_of_self } = answer.moment!;
  return (
    <div className="moment">
      <p>Worded by AI</p>
      <dl aria-label={`Moment of ${day(answer.created_at)}`}>
        <dt>Wanted</dt>
        <dd>{wish}</dd>
        <dt>The other person</dt>
        <dd>{response_of_other}</dd>
        <dt>{page.name}</dt>
        <dd>{response_of_self}</dd>
      </dl>
    </div>
  );
}

function Change({ answer }: { answer: PageAnswer }) {
  return (
    <div className="moment">
      <p>Picked out by AI, word for word</p>
      <dl>
        {answer.change && (
          <>
            <dt>For a change</dt>
            <dd>“{answer.change}”</dd>
          </>
        )}
        {answer.sustain && (
          <>
            <dt>Against it</dt>
            <dd>“{answer.sustain}”</dd>
          </>
        )}
      </dl>
    </div>
  );
}
