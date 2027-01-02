import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { answers, day, dayAndYear } from "../kinds";
import { Section } from "../shell/Section";
import { endedBy, list, nameIn } from "./entries";
import { Themes } from "./Themes";
import type { Client } from "./useClient";

// settings: the address of the settings, which a phone has no tab for
type Props = { client: Client; base: string; settings?: string };

// so many shared themes are named, and more than that are counted
const NAMED = 5;

// what the therapist can read, in the client's hands
export function Sharing({ client, base, settings }: Props) {
  const { share, mine, error } = client;
  const { choices, views } = mine!.sharing;
  const ended = mine!.sharing.ended.at(-1);
  const name = nameIn(choices);
  const [isChoosing, setChoosing] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);

  // the log can have a new line in it
  useEffect(() => {
    client.clear();
    client.readLog().catch(() => {});
  }, []);

  if (!share) {
    return (
      <div className="settings">
        <Section title="Sharing">
          <p>{ended ? endedBy(ended) : "You share with nobody now."}</p>
          <p>
            What a therapist read or copied before stays with them. To share again, ask your therapist
            for a new invitation.
          </p>
        </Section>
        {views.length > 0 && <Log views={views} name={name} />}
      </div>
    );
  }

  const { therapist, themes, shown } = share;
  const kept = choices.filter(({ id }) => !themes.includes(id)).map(({ label }) => label);
  let sharedThemes = "None. So no answer can be seen.";
  if (themes.length > NAMED) sharedThemes = `${choices.length - kept.length} of the ${choices.length} themes in your answers.`;
  else if (themes.length) sharedThemes = `${list(themes.map(name))}.`;

  function close() {
    flushSync(() => setChoosing(false));
    heading.current?.focus();
  }

  return (
    <div className="settings">
      <Section title={`What ${therapist} can read`}>
        <p>
          {shown.length ? answers(shown.length) : "No answers"} now. {therapist} gets an answer only if
          you share it and every theme on it.
        </p>
        <div className="actions">
          <a className="button outlined" href={`#${base}sharing/page`}>
            See the page as {therapist} gets it
          </a>
        </div>
      </Section>
      <Section title="Themes you share" heading={heading}>
        {isChoosing ? (
          <Themes client={client} share={share} onClose={close} />
        ) : choices.length === 0 ? (
          <p>There is no theme to share yet. Themes come with your answers.</p>
        ) : (
          <>
            <p>{sharedThemes}</p>
            {themes.length > 0 && kept.length > 0 && <p className="note">Not shared: {list(kept)}.</p>}
            <div className="actions">
              <button type="button" className="outlined" onClick={() => setChoosing(true)}>
                {themes.length ? "Change the themes" : "Choose themes"}
              </button>
            </div>
          </>
        )}
      </Section>
      <Log views={views} name={name} />
      <Stop client={client} therapist={therapist} since={share.created_at} />
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {settings && (
        <Section title="Settings">
          <p>
            <a href={settings}>Account, your data and appearance</a>
          </p>
        </Section>
      )}
    </div>
  );
}

const TIME: Intl.DateTimeFormatOptions = { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" };

function Log({ views, name }: { views: { therapist: string; viewed_at: string; themes: string[] }[]; name: (id: string) => string }) {
  const last = views[0];
  return (
    <Section title="Who looked">
      {last && (
        <p className="note">
          A page that stays open shows new answers by itself, for up to 12 hours. So an answer can be read
          without a new line here.
        </p>
      )}
      {last ? (
        <details>
          <summary>
            {last.therapist} opened your page {views.length === 1 ? "once" : `${views.length} times`}, last on{" "}
            {day(last.viewed_at)}
          </summary>
          <ul className="log">
            {views.map((view, index) => (
              <li key={index}>
                {view.therapist}, {new Date(view.viewed_at).toLocaleString("en-US", TIME)}
                <span className="note">
                  {" "}
                  {view.themes.length ? `Themes you shared then: ${list(view.themes.map(name))}.` : "You shared no themes then."}
                </span>
              </li>
            ))}
          </ul>
          {views.length === 100 && <p className="hint">The list holds the newest 100.</p>}
        </details>
      ) : (
        <p>Nobody has opened your page yet.</p>
      )}
    </Section>
  );
}

function Stop({ client, therapist, since }: { client: Client; therapist: string; since: string }) {
  const [asking, setAsking] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);

  function keep() {
    flushSync(() => setAsking(false));
    heading.current?.focus();
  }

  return (
    <Section title="Stop sharing" heading={heading}>
      {asking ? (
        <div role="group" aria-label="Are you sure?" className="sure">
          <p id="sure-stop">
            {therapist} will see nothing of yours from then on, and your answers stay with you. What
            was read or copied before stays with them. For 30 days their list says that you no longer
            share, with the date and no reason. To share again you need a new invitation.
          </p>
          <div className="actions">
            <button type="button" className="outlined" aria-describedby="sure-stop" autoFocus onClick={keep}>
              Keep sharing
            </button>
            <button type="button" className="danger" disabled={client.busy !== null} onClick={client.stop}>
              Stop sharing
            </button>
          </div>
        </div>
      ) : (
        <>
          <p>
            You accepted the invitation on {dayAndYear(since)}. You can stop at any time, without giving a
            reason.
          </p>
          <div className="actions">
            <button type="button" className="outlined" onClick={() => setAsking(true)}>
              Stop sharing
            </button>
          </div>
        </>
      )}
    </Section>
  );
}
