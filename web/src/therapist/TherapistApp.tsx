import "./therapist.css";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { type ClientRow, getHealth } from "../api";
import { GONE, useClientPage, useClients, useDemo } from "../demo";
import { day } from "../kinds";
import { useMedia } from "../map/screen";
import { asEnd } from "../client/entries";
import { CrisisButton } from "../shell/Crisis";
import { ClientPageView, type Tab } from "./ClientPageView";
import { Clients, inOrder } from "./Clients";
import { Invite } from "./Invite";

export type Place = { share?: string; tab?: Tab; screen?: "clients" | "invite" | "settings" };

type Props = {
  open: string | null;
  tab: Tab;
  screen: "clients" | "invite" | "settings";
  linkTo: (to: Place) => string;
  // null in the demo
  settings: ReactNode;
};

// whether this server lets real people share at all. null until it has answered
function useIsOpen(isAsked: boolean): boolean | null {
  const [isOpen, setOpen] = useState<boolean | null>(null);
  useEffect(() => {
    if (!isAsked) return;
    let isHere = true;
    getHealth()
      .then((health) => isHere && setOpen(health.sharing))
      .catch(() => {});
    return () => {
      isHere = false;
    };
  }, [isAsked]);
  return isOpen;
}

// all a therapist has: the clients along the side, and the page of the one that is open. On a phone
// the list is a screen of its own
export function TherapistApp({ open, tab, screen, linkTo, settings }: Props) {
  const { clients: all, error, retry } = useClients();
  // the one the therapist just stopped getting answers from leaves the list before the server has
  // sent a new one
  const [ended, setEnded] = useState<{ share: string; name: string } | null>(null);
  const clients = all && all.filter((client) => client.share_id !== ended?.share);
  const isDemo = useDemo() !== null;
  const isPhone = useMedia("(max-width: 47.99rem)");
  const isOpen = useIsOpen(!isDemo);
  const isList = screen === "clients";
  // Where there is room for both, the page beside the list is never empty. It stays the same one
  // when the order changes, as it does when the therapist enters a date on it
  const first = useRef<string | null>(null);
  if (open || isPhone) first.current = null;
  else if (clients) first.current ??= inOrder(clients)[0]?.share_id ?? null;
  const shown = isList ? (open ?? first.current) : null;
  const isSide = !isPhone || (isList && !shown);

  // what there is to say where no client can be opened
  let instead: ReactNode = null;
  if (isList && !shown && (error || (clients && !inOrder(clients).length))) {
    if (isOpen === false) instead = <Closed />;
    else if (error) instead = <Failed error={error} onRetry={retry} />;
    else instead = <NoClients linkTo={linkTo} />;
  }

  const go = (to: Place) => {
    location.hash = linkTo(to).split("#")[1] ?? "";
  };

  function leave(share: string, name: string) {
    first.current = null;
    setEnded({ share, name });
    if (open) go({ screen: "clients" });
  }

  return (
    <div className="app therapist">
      {isSide && (
        <div className="side">
          <p className="brand">
            Depth Map <span>for therapists</span>
          </p>
          {ended && isList && !open && (
            <p role="status" className="note left">
              You no longer get answers from {asEnd(ended.name)}
            </p>
          )}
          {isPhone && instead}
          {!(isPhone && instead && !clients?.length) && (
            <nav aria-label="Clients">
              {isPhone && !instead ? (
                <h1 id="title" tabIndex={-1}>
                  Clients
                </h1>
              ) : (
                <h2>Clients</h2>
              )}
              {clients && <Clients clients={clients} open={shown} linkTo={(share) => linkTo({ share })} />}
              {clients?.length === 0 && <p className="note">No clients yet.</p>}
              {!clients && !error && <p className="note">Loading.</p>}
            </nav>
          )}
          {!isDemo && (
            <div className="foot">
              <a href={linkTo({ screen: "invite" })} aria-current={screen === "invite" ? "page" : undefined}>
                Invite a client
              </a>
              <a href={linkTo({ screen: "settings" })} aria-current={screen === "settings" ? "page" : undefined}>
                Settings
              </a>
              <CrisisButton className="row" />
            </div>
          )}
        </div>
      )}
      {(!isPhone || !isSide) && (
        <div className="pane">
          {isPhone && (
            <header>
              <a href={linkTo({ screen: "clients" })}>All clients</a>
              {!isDemo && <CrisisButton className="quiet small" />}
            </header>
          )}
          <main>
            {shown && (
              <OneClient
                key={shown}
                share={shown}
                row={clients?.find((client) => client.share_id === shown)}
                tab={tab}
                onTab={(next) => go({ share: shown, tab: next })}
                onEnded={(name) => leave(shown, name)}
              />
            )}
            {instead}
            {screen === "invite" && (isOpen === false ? <Closed /> : <Invite />)}
            {screen === "settings" && (
              <>
                <h1 id="title" tabIndex={-1}>
                  Settings
                </h1>
                {settings}
              </>
            )}
          </main>
        </div>
      )}
    </div>
  );
}

type OneProps = {
  share: string;
  row?: ClientRow;
  tab: Tab;
  onTab: (tab: Tab) => void;
  onEnded: (name: string) => void;
};

function OneClient({ share, row, tab, onTab, onEnded }: OneProps) {
  const { page, error, retry, onSession, onAgreed, onEnd } = useClientPage(share);
  if (page) {
    const end = () => onEnd().then(() => onEnded(page.name));
    return <ClientPageView page={page} tab={tab} onTab={onTab} onSession={onSession} onAgreed={onAgreed} onEnd={end} />;
  }
  if (!error) return <p className="waiting">Loading.</p>;
  if (error === GONE) return <Gone row={row} />;
  return <Failed error={error} onRetry={retry} />;
}

// not an error, and there is nothing to try again. The list has the name and the day for 30 days
function Gone({ row }: { row?: ClientRow }) {
  return (
    <div className="empty">
      <p role="status">
        {row?.stopped_on
          ? `${row.name} no longer shares with you, since ${day(row.stopped_on)}. Their page is gone.`
          : "This client no longer shares with you. Their page is gone."}{" "}
        That alone does not say why.
      </p>
    </div>
  );
}

function Failed({ error, onRetry }: { error: string; onRetry: () => void }) {
  return (
    <div className="empty">
      <p role="alert" className="error">
        {error}
      </p>
      <button type="button" className="outlined" onClick={onRetry}>
        Try again
      </button>
    </div>
  );
}

function NoClients({ linkTo }: { linkTo: Props["linkTo"] }) {
  return (
    <div className="empty">
      <h1 id="title" tabIndex={-1}>
        No clients yet
      </h1>
      <p>Invite a client with a link. They read what it is first, and can say no.</p>
      <p className="actions">
        <a className="main" href={linkTo({ screen: "invite" })}>
          Invite a client
        </a>
        <a href="#demo">Open the demo</a>
      </p>
    </div>
  );
}

function Closed() {
  return (
    <div className="empty">
      <h1 id="title" tabIndex={-1}>
        Invitations are closed
      </h1>
      <p>
        Inviting real clients is switched off. Before that can change, a clinician and a lawyer have
        to review it, and the companies that store or read the answers have to agree to handle health
        records.
      </p>
      <p className="actions">
        <a className="main" href="#demo">
          Open the demo
        </a>
      </p>
    </div>
  );
}
