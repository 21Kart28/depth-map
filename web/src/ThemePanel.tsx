import { type FormEvent, type Ref, useRef, useState } from "react";
import type { MapAction, MapResponse, MapTheme, Moment } from "./api";
import { Bead } from "./Bead";
import { EFFECTS, answers, day, isRecurring, togetherWith } from "./kinds";
import { tieKey } from "./MindMap";

type Props = {
  map: MapResponse;
  madeUp: boolean;
  // nothing here changes the Map, and the reader is not the person who wrote the answers
  readOnly: boolean;
  theme: MapTheme;
  shown: Map<string, Moment>;
  yours: Set<string>;
  asOf: string;
  heading: Ref<HTMLHeadingElement>;
  onSelect: (themeId: string) => void;
  onAction: (action: MapAction) => void;
  onClose: () => void;
};

const WORDS = ["often comes before", "helps with", "gets in the way of", "feels the same as"];

export function PanelHead(props: { title: string; heading?: Ref<HTMLHeadingElement>; onClose: () => void }) {
  return (
    <div className="panel-head">
      <h3 ref={props.heading} tabIndex={-1}>
        {props.title}
      </h3>
      <button type="button" className="text" onClick={props.onClose}>
        Close
      </button>
    </div>
  );
}

export function ThemePanel(props: Props) {
  const { map, madeUp, readOnly, theme, shown, yours, asOf, heading, onSelect, onAction, onClose } = props;
  const all = [...map.themes, ...map.emerging];
  const labels = new Map(all.map((other) => [other.id, other.label]));
  const moments = theme.entry_ids.flatMap((id) => shown.get(id) ?? []);
  // a theme that was taken off can still be named by the ones that stayed
  const together = togetherWith(theme, shown).filter((other) => labels.has(other.id));
  const against = theme.contradicting_entry_ids.flatMap((id) => shown.get(id) ?? []);
  const days = moments.map((moment) => day(moment.created_at));
  const [first, last] = [days[0], days[days.length - 1]];
  const own = moments.filter((moment) => yours.has(moment.entry_id)).length;
  const comesBack = isRecurring(theme, asOf);
  const links = map.links.filter(
    ({ source, target }) =>
      (source === theme.id || target === theme.id) && labels.has(source) && labels.has(target),
  );

  return (
    <>
      <PanelHead title={theme.label} heading={heading} onClose={onClose} />
      <p className="note">
        {comesBack
          ? `In ${moments.length} of ${madeUp || readOnly ? "" : "your "}${answers(shown.size)}`
          : answers(moments.length)}
        {moments.length > 1 && (first === last ? ` on ${first}` : `, ${first} to ${last}`)}
        .{" "}
        {own > 0 && (own < moments.length ? `${own} of them yours, the rest made up. ` : "All yours. ")}
        {!comesBack &&
          (theme.source === "clinician"
            ? "Added by hand."
            : `Not a pattern yet: that takes 3 answers over at least 14 days, and ${own ? "in this example all of yours" : "an answer and its follow-ups"} count as one.`)}
        {theme.prompted_count > 0 &&
          moments.length === theme.entry_ids.length &&
          ` In ${theme.prompted_count} of them, the question may have brought it up.`}
      </p>

      <ol className="moments">
        {moments.map((moment) => (
          <li key={moment.entry_id}>
            <p className="note">
              {day(moment.created_at)}
              {yours.has(moment.entry_id) && ", your answer"}
              {moment.client_emotion && `, felt ${moment.client_emotion}`}
              {readOnly && theme.marks[moment.entry_id] && `, marked: ${markOf(theme, moment.entry_id)}`}
            </p>
            <blockquote>{moment.text}</blockquote>
            {!readOnly && (
              <div className="chips" role="group" aria-label={`What it did for you on ${day(moment.created_at)}`}>
                {EFFECTS.map(({ effect, label }) => (
                  <button
                    key={effect}
                    type="button"
                    className={`chip ${effect}`}
                    aria-pressed={theme.marks[moment.entry_id] === effect}
                    onClick={() =>
                      onAction({ action: "mark", theme_id: theme.id, entry_ids: [moment.entry_id], effect })
                    }
                  >
                    <Bead kind={effect} />
                    {label}
                  </button>
                ))}
              </div>
            )}
          </li>
        ))}
      </ol>

      {against.length > 0 && (
        <>
          <h4>Times it went the other way</h4>
          <ul className="moments">
            {against.map((moment) => (
              <li key={moment.entry_id}>
                <p className="note">
                  {day(moment.created_at)}
                  {yours.has(moment.entry_id) && ", your answer"}
                </p>
                <blockquote>{moment.text}</blockquote>
              </li>
            ))}
          </ul>
        </>
      )}

      {together.length > 0 && (
        <>
          <h4>Mentioned together</h4>
          <ul>
            {together.map((other) => (
              <li key={other.id}>
                <button type="button" className="text" onClick={() => onSelect(other.id)}>
                  {labels.get(other.id)}
                </button>
                : in {other.shared.length} of {answers(shown.size)} (
                {other.shared.map((moment) => day(moment.created_at)).join(", ")}).
              </li>
            ))}
          </ul>
          <p className="note">All this says is that they were in the same answers.</p>
        </>
      )}

      {links.length > 0 && (
        <>
          <h4>{readOnly ? "Connections the person drew" : "Connections you drew"}</h4>
          <ul>
            {links.map((link) => (
              <li key={tieKey(link)}>
                {labels.get(link.source)} <em>{link.label}</em> {labels.get(link.target)}{" "}
                {!readOnly && (
                  <button
                    type="button"
                    className="text"
                    onClick={() => onAction({ action: "unlink", theme_id: link.source, into: link.target })}
                  >
                    Remove
                  </button>
                )}
              </li>
            ))}
          </ul>
        </>
      )}

      {!readOnly && (
        <>
          <details>
            <summary>Connect it to another theme</summary>
            <LinkForm theme={theme} others={all.filter((other) => other.id !== theme.id)} onAction={onAction} />
          </details>
          <details>
            <summary>This does not fit</summary>
            <RenameForm key={theme.label} theme={theme} onAction={onAction} />
            <button type="button" className="chip" onClick={() => onAction({ action: "retire", theme_id: theme.id })}>
              Take it off my Map
            </button>
          </details>
        </>
      )}
    </>
  );
}

// "got in the way"
const markOf = (theme: MapTheme, entryId: string) =>
  EFFECTS.find(({ effect }) => effect === theme.marks[entryId])!.label.toLowerCase();

function LinkForm(props: { theme: MapTheme; others: MapTheme[]; onAction: (action: MapAction) => void }) {
  const [choice, setChoice] = useState(WORDS[0]);
  const [own, setOwn] = useState("");
  const [into, setInto] = useState("");
  const other = useRef<HTMLSelectElement>(null);
  const words = choice || own.trim();

  function submit(event: FormEvent) {
    event.preventDefault();
    props.onAction({ action: "link", theme_id: props.theme.id, into, label: words });
    setInto("");
    // the button is disabled again and would drop the focus
    other.current?.focus();
  }

  return (
    <form onSubmit={submit}>
      <p>{props.theme.label}</p>
      <select aria-label="How they connect" value={choice} onChange={(event) => setChoice(event.target.value)}>
        {WORDS.map((text) => (
          <option key={text}>{text}</option>
        ))}
        <option value="">in my own words</option>
      </select>
      {choice === "" && (
        <input
          aria-label="Your words"
          maxLength={60}
          autoComplete="off"
          value={own}
          onChange={(event) => setOwn(event.target.value)}
        />
      )}
      <select
        ref={other}
        aria-label="The other theme"
        value={into}
        onChange={(event) => setInto(event.target.value)}
      >
        <option value="">Pick a theme</option>
        {props.others.map((other) => (
          <option key={other.id} value={other.id}>
            {other.label}
          </option>
        ))}
      </select>
      <button type="submit" disabled={!into || [...words].length < 2}>
        Add connection
      </button>
    </form>
  );
}

function RenameForm({ theme, onAction }: { theme: MapTheme; onAction: (action: MapAction) => void }) {
  const [label, setLabel] = useState(theme.label);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onAction({ action: "rename", theme_id: theme.id, label: label.trim() });
      }}
    >
      <label htmlFor="theme-name">Your words for it</label>
      <input
        id="theme-name"
        maxLength={60}
        autoComplete="off"
        value={label}
        onChange={(event) => setLabel(event.target.value)}
      />
      <button type="submit" disabled={[...label.trim()].length < 2 || label.trim() === theme.label}>
        Rename
      </button>
    </form>
  );
}
