import { createContext, useContext, useRef, useState } from "react";
import type { ClientPage, PageAnswer } from "../api";
import { day } from "../kinds";
import { Mark } from "../map/Mark";
import { usePrinting } from "../map/screen";
import { useLostFocus } from "./useLostFocus";
import { cut, kindOf, labelOf, markOf, themeOf, wordsIn } from "./words";

// while quotes are picked to be copied, each answer on the page has a box to tick
export type Picking = { ids: Set<string>; onTick: (id: string) => void } | null;
export const PickingContext = createContext<Picking>(null);

const WORDS = 45;
// an answer with fewer words than this can need its question to be understood
const FEW = 20;
const isArea = (page: ClientPage, id: string) => Number(themeOf(page, id)?.kind === "area");

type Props = {
  page: ClientPage;
  answer: PageAnswer;
  // as the brief has it: a long one is cut at the end of a sentence, and a theme that the question had
  // asked about says so
  isShort?: boolean;
  isNew?: boolean;
  // themes that were in no shared answer before this one
  firsts?: string[];
  onTheme?: (id: string) => void;
};

// one answer in the client's words, with its date, its themes and the client's own mark
export function Answer({ page, answer, isShort = false, isNew = false, firsts = [], onTheme }: Props) {
  const [isOpen, setOpen] = useState(false);
  const isPrinting = usePrinting();
  const quote = useRef<HTMLQuoteElement>(null);
  useLostFocus(isOpen, () => quote.current);
  const picking = useContext(PickingContext);
  // what is copied is all of it, so that is what has to be read before
  const isWhole = isOpen || isPrinting || picking !== null || !isShort;
  const { start, left } = cut(answer.text, isWhole ? Infinity : WORDS);
  const mark = markOf(answer);
  const date = day(answer.created_at);
  // work or sleep says the least about an answer, so it comes last
  const themes = [...answer.themes].sort((a, b) => isArea(page, a) - isArea(page, b));

  const asideOf = (id: string) =>
    [firsts.includes(id) && "first in shared answers", isShort && answer.asked.includes(id) && "asked"]
      .filter(Boolean)
      .join(", ");

  return (
    <div className="answer" data-answer={answer.id}>
      <p className="when">
        {picking && (
          <input
            type="checkbox"
            aria-label={`Copy the answer of ${date}`}
            checked={picking.ids.has(answer.id)}
            onChange={() => picking.onTick(answer.id)}
          />
        )}
        <time dateTime={answer.created_at}>{date}</time>
        {isNew && <span className="fresh">new</span>}
        {mark && (
          <span className="marked">
            <Mark kind={kindOf(mark)} />
            {page.name} marked this as {mark}
          </span>
        )}
      </p>
      {isShort && wordsIn(answer.text) < FEW && <p className="note">{answer.question}</p>}
      <blockquote ref={quote} tabIndex={-1}>
        {start}
      </blockquote>
      {left > 0 && (
        <button type="button" className="text rest" aria-label={`Read the rest, ${left} more words`} onClick={() => setOpen(true)}>
          {left} more words
        </button>
      )}
      <p className="themes-of">
        {themes.map((id, index) => (
          <span key={id}>
            {index > 0 && ", "}
            {onTheme ? (
              <button type="button" className="theme" onClick={() => onTheme(id)}>
                {labelOf(page, id)}
              </button>
            ) : (
              labelOf(page, id)
            )}
            {asideOf(id) && <span className="first"> ({asideOf(id)})</span>}
          </span>
        ))}
        {answer.sorted_by_client && <span className="sorted">sorted by {page.name}</span>}
      </p>
    </div>
  );
}
