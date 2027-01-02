import { type FormEvent, useContext, useMemo, useRef, useState } from "react";
import type { Again, ClientPage, PageAnswer } from "../api";
import { day } from "../kinds";
import { Mark } from "../map/Mark";
import { sceneOf } from "../map/scene";
import { useMedia, usePrinting } from "../map/screen";
import { Sheet } from "../map/Sheet";
import { placeWords, subjectOfPage } from "../map/subject";
import { Answer, PickingContext } from "./Answer";
import { useLostFocus } from "./useLostFocus";
import { answersOf, kindOf, labelOf, markOf, more, opening, themeOf } from "./words";

// so many new answers in the client's words, older ones that helped, and themes in the table
const WHOLE = 5;
const LINES = 1;
const ROWS = 5;

// what a line of the brief opens
export type Goes = {
  toTheme: (id: string | null) => void;
  toAnswers: (filter: string) => void;
};

type Props = Goes & {
  page: ClientPage;
  // without it the line can be read and not changed
  onAgreed?: (text: string | null) => Promise<void>;
  // asks for the date of the last session where there is none
  onDates?: () => void;
};

// One page to read before a session. The server sends ids and counts, the sentences are made here,
// and everything in quotes is the client's. Nothing on it is written by a model
export function Brief({ page, onAgreed, onDates, toTheme, toAnswers }: Props) {
  return (
    <div className="brief">
      <div className="brief-words">
        <Wanted page={page} />
        <Agreed page={page} onAgreed={onAgreed} />
        {page.answers.length > 0 ? (
          <Fresh page={page} onDates={onDates} toTheme={toTheme} toAnswers={toAnswers} />
        ) : (
          <section>
            <h2>Shared answers</h2>
            <p>
              {page.name} has accepted and shares nothing yet. That is for {page.name} to decide.
            </p>
          </section>
        )}
        <Different page={page} toTheme={toTheme} toAnswers={toAnswers} />
      </div>
      <div className="brief-map">
        <Themes page={page} toTheme={toTheme} />
      </div>
      <p className="note brief-limits">
        Counts and quotes, not an assessment. Answers and lines that the check flags are never shown,
        and you are not told. The check misses some. Nobody watches this page. Ask {page.name} directly
        about safety.
      </p>
    </div>
  );
}

// on the first page both stand under a heading of their own
type Title = "h2" | "h3";

export function Wanted({ page, title: Title = "h2" }: { page: ClientPage; title?: Title }) {
  return (
    <section>
      <Title>{page.name} wants to talk about</Title>
      {page.agenda ? (
        <>
          {page.agenda_at && <p className="when">{day(page.agenda_at)}</p>}
          <blockquote>{page.agenda}</blockquote>
        </>
      ) : (
        // never "added nothing": a line may have been held back, and the page cannot say so
        <p>
          No line to show. If the danger check flags a line, it is not shown here and you are not
          told. Ask {page.name} about it.
        </p>
      )}
    </section>
  );
}

type AgreedProps = { page: ClientPage; onAgreed?: Props["onAgreed"]; title?: Title };

export function Agreed({ page, onAgreed, title: Title = "h2" }: AgreedProps) {
  const [isOpen, setOpen] = useState(false);
  const [error, setError] = useState("");
  const button = useRef<HTMLButtonElement>(null);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = (new FormData(event.currentTarget).get("agreed") as string).trim();
    try {
      await onAgreed!(text || null);
      close();
    } catch (failure) {
      setError((failure as Error).message);
    }
  }

  function close() {
    setError("");
    setOpen(false);
    setTimeout(() => button.current?.focus());
  }

  if (isOpen) {
    return (
      <section>
        <form className="inline-form" onSubmit={save}>
          <label htmlFor="agreed">Agreed last time</label>
          <textarea id="agreed" name="agreed" rows={2} maxLength={300} defaultValue={page.agreed ?? ""} autoFocus />
          <p className="note">
            One small step you both agreed. {page.name} reads this too, on a device that others may
            pick up. Not for safety plans or anything private. It may be part of the record, so copy
            it into your notes.
          </p>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <div className="actions">
            <button type="submit" className="outlined small">
              Save
            </button>
            <button type="button" className="quiet small" onClick={close}>
              Cancel
            </button>
          </div>
        </form>
      </section>
    );
  }
  return (
    <section>
      <Title>Agreed last time</Title>
      <p className="line">
        {page.agreed ?? "Nothing entered."}{" "}
        {onAgreed && (
          <button ref={button} type="button" className="text edit" onClick={() => setOpen(true)}>
            {page.agreed ? "Edit" : "Add a line"}
          </button>
        )}
      </p>
    </section>
  );
}

// the answers in the part with what is new, and those there is no room for
export function freshOn({ brief, answers }: ClientPage) {
  // without the date of a session nothing is new, and the newest answers stand here instead
  const fresh = brief.since ? answersOf({ answers }, brief.new) : [...answers].reverse();
  return { shown: fresh.slice(0, WHOLE), left: fresh.slice(WHOLE) };
}

// "2 more answers, Dec 20 and Dec 19"
function restOf(left: PageAnswer[]): string {
  const days = [...new Set(left.map((answer) => day(answer.created_at)))];
  const dates = days.length > 2 ? `${days[0]} to ${days.at(-1)}` : days.join(" and ");
  return `${more(left.length, "more answer")}, ${dates}`;
}

function Fresh({ page, onDates, toTheme, toAnswers }: Goes & { page: ClientPage; onDates?: () => void }) {
  const { brief } = page;
  const { shown, left } = freshOn(page);
  // a theme is new in the first answer it is in, and not again in the next one
  const firstsOf = (id: string) =>
    brief.first_themes.filter(
      (theme) => page.answers.find((answer) => answer.themes.includes(theme))?.id === id,
    );

  return (
    <section>
      <h2>{brief.since ? `New since ${day(brief.since)}` : "Newest answers"}</h2>
      {!brief.since && (
        <p>
          No session date yet. These are the newest answers.{" "}
          {onDates && (
            <button type="button" className="text edit" onClick={onDates}>
              Add the date
            </button>
          )}
        </p>
      )}
      {brief.since && shown.length === 0 && (
        <p>
          No shared answers since {day(brief.since)}. That alone does not say why.
        </p>
      )}
      <ol className="answers-list">
        {shown.map((answer) => (
          <li key={answer.id}>
            <Answer page={page} answer={answer} isShort firsts={firstsOf(answer.id)} onTheme={toTheme} />
          </li>
        ))}
      </ol>
      {left.length > 0 && (
        <button type="button" className="text" onClick={() => toAnswers("all")}>
          {restOf(left)}
        </button>
      )}
    </section>
  );
}

type LineProps = {
  page: ClientPage;
  answer: PageAnswer;
  // the theme that went the other way this time
  instead?: string;
  onTheme: (id: string) => void;
};

// how an answer begins, until someone wants to read all of it
function Line({ page, answer, instead, onTheme }: LineProps) {
  const [isOpen, setOpen] = useState(false);
  const isPrinting = usePrinting();
  const isPicking = useContext(PickingContext) !== null;
  const mark = markOf(answer);
  const item = useRef<HTMLLIElement>(null);
  useLostFocus(isOpen, () => item.current?.querySelector("blockquote"));
  if (isOpen || isPrinting || isPicking) {
    return (
      <li ref={item}>
        <Answer page={page} answer={answer} onTheme={onTheme} />
      </li>
    );
  }
  return (
    <li ref={item} className="closed">
      <button type="button" aria-expanded={false} onClick={() => setOpen(true)}>
        <time dateTime={answer.created_at}>{day(answer.created_at)}</time>
        <span>
          {mark && <Mark kind={kindOf(mark)} label={`Marked as ${mark}`} />}“{opening(answer.text, 45)}”
          {instead && <span className="note"> {labelOf(page, instead)}</span>}
        </span>
      </button>
    </li>
  );
}

// what helped, and when a theme went the other way, from before the last session. The new ones
// have their place above
function Different({ page, toTheme, toAnswers }: Goes & { page: ClientPage }) {
  const { brief } = page;
  const fresh = new Set(brief.since ? brief.new : []);
  const ids = [...new Set(brief.different.map(({ answer }) => answer))].filter((id) => !fresh.has(id));
  const found = answersOf(page, ids);
  if (!found.length) return null;
  const left = found.length - LINES;
  return (
    <section>
      <h2>
        {found.every((answer) => markOf(answer) === "helped") ? "Marked as helped" : "Marked as helped, or went differently"}
      </h2>
      <ol className="answers-list">
        {found.slice(0, LINES).map((answer) => (
          <Line
            key={answer.id}
            page={page}
            answer={answer}
            instead={markOf(answer) ? undefined : brief.different.find((one) => one.answer === answer.id)?.theme}
            onTheme={toTheme}
          />
        ))}
      </ol>
      {left > 0 && (
        <button type="button" className="text" onClick={() => toAnswers("different")}>
          {left} more like this
        </button>
      )}
    </section>
  );
}

// the map, and under it a row for each theme that came up again. Pointing at a row lights its circle
export function Themes({ page, toTheme }: Pick<Goes, "toTheme"> & { page: ClientPage }) {
  const [lit, setLit] = useState<string | null>(null);
  // too small for names and fingers, so all of it opens the map
  const isPicture = useMedia("(max-width: 47.99rem)");
  const subject = useMemo(() => subjectOfPage(page), [page]);
  const scene = useMemo(() => sceneOf(page.map, subject.fresh), [page, subject]);
  if (!page.answers.length) return null;
  const { left } = rowsOf(page);
  const once = page.map.emerging;
  return (
    <section>
      <h2>Themes in shared answers</h2>
      <div className="brief-sheet">
        <Sheet
          scene={scene}
          name={page.name}
          areas={subject.areas}
          fresh={subject.fresh}
          isSmall
          picked={null}
          lit={lit}
          onPick={isPicture ? undefined : (id) => toTheme(id)}
          onLight={setLit}
          describe={placeWords}
        />
        {isPicture && (
          <button type="button" className="whole" aria-label="Open the map" onClick={() => toTheme(null)} />
        )}
      </div>
      <p className="note">In the shaded area: came up again. A line: in the same answer, not a cause.</p>
      <Rows page={page} onTheme={toTheme} onLight={setLit} />
      <ul className="opens">
        {left > 0 && (
          <li>
            <button type="button" className="text" onClick={() => toTheme(null)}>
              {left} more that came up again
            </button>
          </li>
        )}
        {once.length > 0 && (
          <li>
            <button type="button" className="text" onClick={() => toTheme(null)}>
              {once.some((theme) => theme.count > 2)
                ? `${more(once.length, "other theme")} came up`
                : `${more(once.length, "theme")} came up once or twice`}
            </button>
          </li>
        )}
      </ul>
    </section>
  );
}

// what came up again, and an area of life always among it: work alone explains the largest circle
function rowsOf({ brief }: ClientPage) {
  const areas = brief.areas.slice(0, Math.max(1, ROWS - brief.recurring.length));
  const patterns = brief.recurring.slice(0, ROWS - areas.length);
  const all = brief.recurring.length + brief.areas.length;
  return { patterns, areas, left: all - patterns.length - areas.length };
}

type RowsProps = { page: ClientPage; onTheme?: (id: string) => void; onLight?: (id: string | null) => void };

// how often each theme came up, and how often because a question asked about it
export function Rows({ page, onTheme, onLight }: RowsProps) {
  const { patterns, areas } = rowsOf(page);
  if (!patterns.length && !areas.length) {
    return <p className="rows">Nothing recurring yet. That takes 3 answers over at least 14 days.</p>;
  }
  const row = ({ theme, count, asked, last_on }: Again) => {
    const label = labelOf(page, theme);
    const clinical = themeOf(page, theme)?.clinical;
    const name = (
      <>
        {label}
        {clinical && clinical !== label && <span className="clinical">{clinical}</span>}
      </>
    );
    return (
      <tr key={theme} onPointerEnter={() => onLight?.(theme)} onPointerLeave={() => onLight?.(null)}>
        <th scope="row">
          {onTheme ? (
            <button
              type="button"
              onClick={() => onTheme(theme)}
              onFocus={() => onLight?.(theme)}
              onBlur={() => onLight?.(null)}
            >
              {name}
            </button>
          ) : (
            name
          )}
        </th>
        <td>
          {count} of {page.brief.total}
        </td>
        <td>{day(last_on)}</td>
        <td>{asked === count ? `all ${count}` : asked ? `${asked} of ${count}` : "none"}</td>
      </tr>
    );
  };
  return (
    <table className="rows">
      <thead>
        <tr>
          <th scope="col">Came up again</th>
          <th scope="col">Answers{page.brief.first_on && ` since ${day(page.brief.first_on).replace(" ", "\u00a0")}`}</th>
          <th scope="col">Last</th>
          <th scope="col">Asked about</th>
        </tr>
      </thead>
      {patterns.length > 0 && <tbody>{patterns.map(row)}</tbody>}
      {areas.length > 0 && (
        <tbody>
          <tr>
            <th scope="rowgroup" colSpan={4}>
              Areas of life
            </th>
          </tr>
          {areas.map(row)}
        </tbody>
      )}
    </table>
  );
}
