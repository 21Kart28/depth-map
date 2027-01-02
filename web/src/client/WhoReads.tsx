import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import type { StoredEntry } from "../api";
import { IN_DANGER } from "../crisis";
import { answers } from "../kinds";
import { Linked } from "../Linked";
import { backWith, list, nameIn, reachOf, sorterOf, themesOf, unshared } from "./entries";
import { PickTheme } from "./PickTheme";
import { Told } from "./Told";
import type { Client } from "./useClient";
import { Worded, isWorded } from "./Worded";

// isNew: it was saved a moment ago, and the client has not said yet who may read it
// onSee: to the therapist's page with this answer on it, in the demo
type Props = { client: Client; entry: StoredEntry; isNew?: boolean; onSee?: () => void };

// a theme the client took off while this is on the screen. wasSeen: the therapist could read the
// answer until then, so putting the theme back shares it again
type Off = { theme: string; wasSeen: boolean };

const same = (some: string[], others: string[]) =>
  some.length === others.length && some.every((id) => others.includes(id));

// under an answer: how it is sorted, who can read it, and the buttons that change either
export function WhoReads({ client, entry, isNew = false, onSee }: Props) {
  const { mine, share, busy, sent } = client;
  const [off, setOff] = useState<Off[]>([]);
  const [isTakenBack, setTakenBack] = useState(false);
  // what the client wants to share, while the page says what sharing means. theme: the one they
  // picked for an answer without any
  const [first, setFirst] = useState<{ theme?: string } | null>(null);
  const said = useRef<HTMLDivElement>(null);
  const told = useRef<HTMLDivElement>(null);
  const therapist = share?.therapist;
  const name = nameIn(mine!.sharing.choices);
  const found = entry.analysis?.themes ?? [];
  const themes = themesOf(entry);
  const reach = reachOf(entry, share);
  const isKept = isNew && sent?.isKept === true;
  const disabled = busy !== null;
  // in the same order as before, also with one taken off
  const rows = [...new Set([...found, ...themes])].filter(
    (id) => themes.includes(id) || off.some(({ theme }) => theme === id),
  );

  async function takeOff(theme: string) {
    const before = { theme, wasSeen: reach === "seen" };
    setFirst(null);
    if (await client.sort(entry.id, themes.filter((id) => id !== theme))) setOff((now) => [...now, before]);
  }

  async function putBack(theme: string) {
    const next = rows.filter((id) => id === theme || themes.includes(id));
    const { wasSeen } = off.find((each) => each.theme === theme)!;
    setFirst(null);
    if (await client.sort(entry.id, same(next, found) ? null : next, wasSeen)) {
      setOff((now) => now.filter((each) => each.theme !== theme));
    }
  }

  // the button that was used is gone then
  function decided() {
    flushSync(() => setOff((now) => now.map((each) => ({ ...each, wasSeen: false }))));
    said.current?.focus({ preventScroll: true });
  }

  // with the themes on it that are not shared yet
  async function shareNow(theme?: string) {
    const also = unshared(theme ? [theme] : themes, share);
    const worked = theme
      ? await client.sort(entry.id, [theme], true, also)
      : await client.release(entry.id, true, also);
    if (!worked) return;
    setFirst(null);
    setTakenBack(false);
    decided();
  }

  function letThemSee(theme?: string) {
    if (share!.themes.length) return shareNow(theme);
    flushSync(() => setFirst({ theme }));
    told.current?.focus({ preventScroll: true });
  }

  function notNow() {
    flushSync(() => setFirst(null));
    said.current?.focus({ preventScroll: true });
  }

  async function takeBack() {
    if (!(await client.release(entry.id, false))) return;
    setTakenBack(true);
    decided();
  }

  function keep() {
    client.keep(entry.id);
    decided();
  }

  function alsoShared(ids: string[]) {
    const missing = unshared(ids, share);
    if (!share || !missing.length) return null;
    const others = mine!.entries.filter((each) => each !== entry);
    const back = backWith([...share.themes, ...missing], others, share).length;
    return (
      <p>
        You do not share <strong>{list(missing.map(name))}</strong> yet. If you share this answer, you share{" "}
        {missing.length > 1 ? "those themes" : "that theme"} too.{" "}
        {back > 0 ? `${answers(back)} you shared before can be read again too.` : "Other answers stay as they are."}
      </p>
    );
  }

  const picked = (entry.own_themes ?? []).filter((id) => !found.includes(id));
  let sortedBy = `${sorterOf(entry)} sorted this answer. It can be wrong.`;
  if (picked.length) {
    sortedBy = `You picked ${list(picked.map(name))}.`;
    if (therapist) sortedBy += ` ${therapist} reads that you did${reach === "seen" ? "" : " if you share the answer"}.`;
  } else if (entry.own_themes) sortedBy = "You changed the themes of this answer.";
  if (entry.own_themes && isWorded(entry)) sortedBy += " The AI wording is left out.";

  const isOpen = isNew && !isKept;
  const isHeld = reach === "can" || reach === "held";

  return (
    <div className="who-reads">
      {rows.length > 0 && (
        <div className="sorted">
          <p className="note">{sortedBy}</p>
          <ul>
            {rows.map((id) => {
              const isOn = themes.includes(id);
              const word = isOn ? "Does not fit" : "Undo";
              return (
                <li key={id}>
                  <span className={isOn ? undefined : "off"}>
                    {name(id)}
                    {!isOn && ", taken off"}
                  </span>
                  <button
                    type="button"
                    className="text"
                    aria-label={`${word}: ${name(id)}`}
                    // not disabled, or the keyboard would lose its place
                    aria-disabled={disabled}
                    onClick={() => !disabled && (isOn ? takeOff(id) : putBack(id))}
                  >
                    {word}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
      {!entry.own_themes && found.length > 0 && (
        <Worded entry={entry} therapist={therapist} isSeen={reach === "seen"} />
      )}
      {therapist && first && (
        <div ref={told} tabIndex={-1}>
          <Told
            therapist={therapist}
            first="answer"
            disabled={disabled}
            onYes={() => shareNow(first.theme)}
            onNo={notNow}
          />
        </div>
      )}
      {therapist && reach === "bare" && !first && (
        <PickTheme
          why={
            entry.own_themes
              ? `This answer has no theme now, so ${therapist} does not see it. To share it, pick a theme.`
              : `No theme fits this answer. Pick one to share it with ${therapist}, or keep it to yourself.`
          }
          therapist={therapist}
          shared={share.themes}
          disabled={disabled}
          nameOf={name}
          alsoShared={(theme) => alsoShared([theme])}
          onShare={letThemSee}
          onKeep={isOpen ? keep : undefined}
        />
      )}
      <div ref={said} role="status" tabIndex={-1}>
        {reach === "seen" && <p>{therapist} can read this answer.</p>}
        {therapist && reach !== "seen" && isTakenBack && (
          <p>{therapist} does not see this answer any more. They may have read it before.</p>
        )}
        {therapist && reach !== "seen" && !isTakenBack && (reach === "flagged" || isKept || (isHeld && !isNew)) && (
          <p>{therapist} does not see this answer.</p>
        )}
        {!therapist && <p>No therapist sees this answer.</p>}
      </div>
      {reach === "flagged" && (
        <p>
          <Linked text={IN_DANGER} />
        </p>
      )}
      {reach === "seen" && (
        <div className="actions">
          {onSee && (
            <button type="button" className="main" onClick={onSee}>
              See it as {therapist}
            </button>
          )}
          <button type="button" className="outlined" disabled={disabled} onClick={takeBack}>
            Take it back
          </button>
        </div>
      )}
      {therapist && isHeld && !first && (
        <>
          {alsoShared(themes)}
          <div className={isOpen ? "actions choice" : "actions"}>
            <button type="button" className="outlined" disabled={disabled} onClick={() => letThemSee()}>
              Let {therapist} see it
            </button>
            {isOpen && (
              <button type="button" className="outlined" disabled={disabled} onClick={keep}>
                Keep it to myself
              </button>
            )}
          </div>
          {isOpen && (
            <p className="note">
              {therapist} does not see what you skip or keep. You can change this later under Answers.
            </p>
          )}
        </>
      )}
    </div>
  );
}
