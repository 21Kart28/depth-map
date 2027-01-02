import { type FormEvent, type Ref, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { Effect, MapAction, MapLink, Moment } from "../api";
import { EFFECTS, KINDS, day } from "../kinds";
import { Mark } from "./Mark";
import { type Pair, type Place, type Scene, firstOn, lastOn } from "./scene";
import { type Subject, askedWords, markWords } from "./subject";

// the most answers a panel shows at once
const SHOWN = 6;
// and the most themes it came up together with
const TOGETHER = 4;
const WORDS = ["often comes before", "helps with", "gets in the way of", "feels the same as"];

type Props = {
  subject: Subject;
  scene: Scene;
  place: Place;
  // the answer whose mark on the map was picked
  entry: string | null;
  heading: Ref<HTMLHeadingElement>;
  onPick: (id: string) => void;
  onPair: (pair: Pair) => void;
  onClose: () => void;
  onAction?: (action: MapAction) => void;
};

// what the map holds on one theme: how often it came up, and the words behind it
export function ThemePanel({ subject, scene, place, entry, heading, onPick, onPair, onClose, onAction }: Props) {
  const theme = [...subject.map.themes, ...subject.map.emerging].find(({ id }) => id === place.id)!;
  const clinical = subject.clinical(place.id);
  const labels = new Map(scene.places.map((other) => [other.id, other.label]));
  const links = scene.links.filter((link) => [link.source, link.target].includes(place.id));
  const pairs = scene.pairs.filter((pair) => pair.ids.includes(place.id));
  const [showsPairs, setShowsPairs] = useState(pairs.length <= TOGETHER + 1);
  const against = scene.moments.filter((moment) => theme.contradicting_entry_ids.includes(moment.entry_id));
  const newest = [...place.moments].reverse();
  const [showsAll, setShowsAll] = useState(newest.findIndex((moment) => moment.entry_id === entry) >= SHOWN);
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    if (entry) list.current?.querySelector(`[data-entry="${entry}"]`)?.scrollIntoView({ block: "nearest" });
  }, [entry]);

  const total = scene.moments.length;
  const count = place.moments.length;
  const asked = subject.asked(place);
  return (
    <>
      <div className="map-head">
        <h2 ref={heading} tabIndex={-1}>
          {place.label}
        </h2>
        <button type="button" className="text" onClick={onClose}>
          Close
        </button>
      </div>
      {clinical && clinical !== place.label && <p className="clinical">{clinical}</p>}
      <p>
        In {count} of {total} {subject.name ? "shared " : ""}
        {total === 1 ? "answer" : "answers"}, {day(firstOn(place))}
        {count > 1 && ` to ${day(lastOn(place))}`}. {askedWords(asked, count)}{" "}
        {markWords(place, subject.name)}
      </p>
      {subject.kind(place.id) === "area" && <p className="note">An area of life, not a pattern.</p>}
      {!place.isRecurring && <p className="note">Not recurring. That takes 3 answers over at least 14 days.</p>}

      {links.length > 0 && (
        <section>
          <h3>{subject.name ? `Linked by ${subject.name}` : "Links you drew"}</h3>
          <ul>
            {links.map((link) => (
              <li key={`${link.source} ${link.target}`}>
                <LinkWords link={link} id={place.id} labels={labels} onPick={onPick} />
                {onAction && (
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
        </section>
      )}

      {pairs.length > 0 && (
        <section>
          <h3>In the same answers</h3>
          <ul>
            {(showsPairs ? pairs : pairs.slice(0, TOGETHER)).map((pair) => {
              const other = pair.ids[pair.ids[0] === place.id ? 1 : 0];
              const times = pair.answers.length;
              return (
                <li key={other}>
                  <button type="button" className="map-row" onClick={() => onPair(pair)}>
                    <span>{labels.get(other)}</span>
                    <span className="note">{times === 1 ? "1 answer" : `${times} answers`}</span>
                  </button>
                </li>
              );
            })}
          </ul>
          {!showsPairs && (
            <button type="button" className="text" onClick={() => setShowsPairs(true)}>
              {pairs.length - TOGETHER} more
            </button>
          )}
        </section>
      )}

      <ol ref={list} className="map-answers">
        {(showsAll ? newest : newest.slice(0, SHOWN)).map((moment) => (
          <li key={moment.entry_id} data-entry={moment.entry_id} data-picked={moment.entry_id === entry || undefined}>
            <p className="note">
              <time dateTime={moment.created_at}>{day(moment.created_at)}</time>
              {subject.fresh.has(moment.entry_id) && <span className="fresh">new</span>}
            </p>
            <blockquote>{moment.text}</blockquote>
            <Effects
              place={place}
              moment={moment}
              onMark={
                onAction &&
                ((effect) =>
                  onAction({ action: "mark", theme_id: place.id, entry_ids: [moment.entry_id], effect }))
              }
            />
          </li>
        ))}
      </ol>
      {!showsAll && newest.length > SHOWN && (
        <button type="button" className="outlined small" onClick={() => setShowsAll(true)}>
          Show all {newest.length}
        </button>
      )}

      {against.length > 0 && (
        <section>
          <h3>Times it went differently</h3>
          <ol className="map-answers">
            {against.map((moment) => (
              <li key={moment.entry_id}>
                <p className="note">
                  <time dateTime={moment.created_at}>{day(moment.created_at)}</time>
                </p>
                <blockquote>{moment.text}</blockquote>
              </li>
            ))}
          </ol>
        </section>
      )}

      {onAction && (
        <section>
          <details>
            <summary>Link it to another theme</summary>
            <LinkForm place={place} others={scene.places.filter((other) => other !== place)} onAction={onAction} />
          </details>
          <details>
            <summary>Rename it or take it off</summary>
            <RenameForm key={place.label} place={place} onAction={onAction} />
            <button
              type="button"
              className="outlined small"
              onClick={() => onAction({ action: "retire", theme_id: place.id })}
            >
              Take it off my map
            </button>
          </details>
        </section>
      )}
    </>
  );
}

// What the theme did that time. An answer that had its mark when the panel opened says it in one
// line, and "Change" brings the four choices back
function Effects(props: { place: Place; moment: Moment; onMark?: (effect: Effect) => void }) {
  const { place, moment, onMark } = props;
  const kind = place.marks[place.moments.indexOf(moment)];
  const [choosing, setChoosing] = useState(kind === "unmarked");
  const choices = useRef<HTMLDivElement>(null);
  const date = day(moment.created_at);

  // for a reader an answer without a mark has nothing to say
  if (!onMark && kind === "unmarked") return null;
  if (!onMark || (!choosing && kind !== "unmarked")) {
    return (
      <p className="map-effect">
        <Mark kind={kind} />
        {KINDS.find((item) => item.kind === kind)!.label}
        {onMark && (
          <button
            type="button"
            className="text"
            aria-label={`Change what it did on ${date}`}
            onClick={() => {
              flushSync(() => setChoosing(true));
              choices.current?.querySelector<HTMLElement>("[aria-pressed=true]")?.focus();
            }}
          >
            Change
          </button>
        )}
      </p>
    );
  }
  return (
    <div className="map-choices" role="group" aria-label={`What it did for you on ${date}`} ref={choices}>
      {EFFECTS.map(({ effect, label }) => (
        <button key={effect} type="button" aria-pressed={kind === effect} onClick={() => onMark(effect)}>
          <Mark kind={effect} />
          {label}
        </button>
      ))}
    </div>
  );
}

// the two themes with the person's words between them. The one that is not open can be picked
function LinkWords(props: {
  link: MapLink;
  id: string;
  labels: Map<string, string>;
  onPick: (id: string) => void;
}) {
  const { link, id, labels, onPick } = props;
  const name = (end: string) =>
    end === id ? (
      labels.get(end)
    ) : (
      <button type="button" className="text" onClick={() => onPick(end)}>
        {labels.get(end)}
      </button>
    );
  return (
    <span>
      {name(link.source)} “{link.label}” {name(link.target)}{" "}
    </span>
  );
}

function LinkForm(props: { place: Place; others: Place[]; onAction: (action: MapAction) => void }) {
  const [choice, setChoice] = useState(WORDS[0]);
  const [own, setOwn] = useState("");
  const [into, setInto] = useState("");
  const other = useRef<HTMLSelectElement>(null);
  const words = choice || own.trim();

  function submit(event: FormEvent) {
    event.preventDefault();
    props.onAction({ action: "link", theme_id: props.place.id, into, label: words });
    setInto("");
    // the button is disabled again and would drop the focus
    other.current?.focus();
  }

  return (
    <form onSubmit={submit}>
      <p>{props.place.label}</p>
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
      <select ref={other} aria-label="The other theme" value={into} onChange={(event) => setInto(event.target.value)}>
        <option value="">Pick a theme</option>
        {props.others.map((one) => (
          <option key={one.id} value={one.id}>
            {one.label}
          </option>
        ))}
      </select>
      <button type="submit" className="outlined small" disabled={!into || [...words].length < 2}>
        Add the link
      </button>
    </form>
  );
}

function RenameForm({ place, onAction }: { place: Place; onAction: (action: MapAction) => void }) {
  const [label, setLabel] = useState(place.label);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        onAction({ action: "rename", theme_id: place.id, label: label.trim() });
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
      <button
        type="submit"
        className="outlined small"
        disabled={[...label.trim()].length < 2 || label.trim() === place.label}
      >
        Rename
      </button>
    </form>
  );
}
