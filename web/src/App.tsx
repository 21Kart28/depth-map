import { type ReactNode, useEffect, useRef, useState } from "react";
import { AccountDialog, SignInAgain } from "./Account";
import { nameOf } from "./AnalysisView";
import { type MapResponse, isSafeResponse } from "./api";
import { Invitation } from "./client/Invitation";
import { keptInvitation } from "./client/invited";
import { OwnClient } from "./client/OwnClient";
import { worldAt } from "./demo/world";
import { FrontPage } from "./front/FrontPage";
import { type GoogleReturn, MoveAnswers, useGoogleReturn } from "./google";
import { MapView } from "./MapView";
import { NoTherapist } from "./NoTherapist";
import { SELF_SERVE } from "./selfServe";
import { savedSession } from "./session";
import { Settings } from "./Settings";
import { SCREENS, SETTINGS, type Screen, focusTitle, go, useHash } from "./shell/address";
import { Shell } from "./shell/Shell";
import { type Journal, useJournal } from "./shell/useJournal";
import { SignIn } from "./SignIn";
import { listen } from "./signals";
import { SummaryScreen } from "./Summary";
import type { Tab } from "./therapist/ClientPageView";
import { type Place, TherapistApp } from "./therapist/TherapistApp";
import { Today } from "./Today";
import { YourAnswers } from "./YourAnswers";

type Dialog = "new" | "sign in" | null;

// Everything outside the demo: the first page, the way in, and then the screens of a therapist, of
// a client, or of someone with a journal from before there were therapists
export function App() {
  const journal = useJournal();
  const google = useGoogleReturn();
  const [screen, ...rest] = useHash().split("/");
  // which form the dialog shows
  const [dialog, setDialog] = useState<Dialog>(null);
  const inside = journal.inside && google.state !== "working";

  const cameFromGoogle = useRef(false);
  useEffect(() => {
    if (google.state === "working") cameFromGoogle.current = true;
    else if (google.state === "none" && cameFromGoogle.current) {
      journal.signedIn();
      const code = keptInvitation();
      if (code) go(`invite/${encodeURIComponent(code)}`);
    }
  }, [google.state]);

  // the form or the screen that was used is gone, and the focus with it
  const wasInside = useRef(inside);
  useEffect(() => {
    if (wasInside.current === inside) return;
    wasInside.current = inside;
    window.scrollTo(0, 0);
    focusTitle();
  }, [inside]);

  const { reload } = journal;
  const again = useRef(reload);
  again.current = reload;
  useEffect(() => listen("signed out", () => void again.current()), []);

  if (screen === "invite" && rest[0] && google.state !== "working") {
    return (
      <Invitation
        key={rest[0]}
        code={decodeURIComponent(rest[0])}
        journal={journal}
        onAccepted={() => reload().then(() => go("today"))}
      />
    );
  }

  if (!inside) {
    const wantsIn = screen === "signin" || google.state !== "none" || savedSession() || journal.farewell;
    return wantsIn ? <SignIn journal={journal} google={google} /> : <First />;
  }

  const above = (
    <>
      {google.state === "failed" && (
        <p role="alert" className="error">
          {google.error}
        </p>
      )}
      {google.guestAnswers > 0 && (
        <MoveAnswers count={google.guestAnswers} canMove={!journal.isTherapist} onDone={reload} />
      )}
      {journal.signedOut && (
        <SignInAgain name={journal.signedOut} onDone={journal.signedIn} onGuest={journal.goOnAsGuest} />
      )}
    </>
  );
  const settings = <Settings journal={journal} onAccount={setDialog} />;
  const dialogs = dialog && (
    <AccountDialog
      isNew={dialog === "new"}
      me={journal.me}
      name={journal.signedOut ?? undefined}
      onSwap={() => setDialog(dialog === "new" ? "sign in" : "new")}
      onDone={() => {
        setDialog(null);
        focusTitle();
        if (dialog === "new") journal.madeAccount();
        else journal.signedIn();
      }}
      onClose={() => setDialog(null)}
    />
  );

  if (journal.side === "therapist") {
    return <OwnTherapist key={journal.name} screen={screen} rest={rest} above={above} settings={settings} />;
  }
  if (journal.side === "client") {
    return (
      <OwnClient
        // the words in the box stay when the sign-in has ended, and are gone for another account
        key={journal.name ?? journal.signedOut}
        name={journal.shownName ?? journal.signedOut}
        at={[screen, ...rest].join("/")}
        settings={settings}
        onRefresh={reload}
      >
        {above}
      </OwnClient>
    );
  }
  if (journal.side === "none" && !SELF_SERVE) {
    const isSettings = screen === "settings";
    return (
      <Shell
        screens={[{ id: "today", name: "Start" }, SETTINGS]}
        screen={isSettings ? "settings" : "today"}
        name={journal.shownName}
      >
        {above}
        {isSettings ? settings : <NoTherapist />}
      </Shell>
    );
  }
  return (
    <OwnJournal journal={journal} google={google} screen={screen} item={rest[0] ?? null} onNewAccount={() => setDialog("new")} settings={settings}>
      {above}
      {dialogs}
    </OwnJournal>
  );
}

// the made-up people on the first page are the ones of the demo
function First() {
  const [world] = useState(() => worldAt(Date.now()));
  const [maya] = Object.values(world.pages);
  const own = world.mine[maya.name];
  // one she shared, which stands nowhere else on the page, and one she kept
  const both = ["m13", "m24"].map((id) => own.entries.find((entry) => entry.id === id)!);
  useEffect(() => {
    document.title = "Depth Map for therapists";
  }, []);
  return (
    <FrontPage
      page={maya}
      therapist={world.therapist}
      answers={both.map((entry) => ({
        id: entry.id,
        created_at: entry.created_at,
        question: entry.question_text,
        text: entry.response,
        themes: entry.analysis!.themes.map(nameOf),
      }))}
      onDemo={() => go("demo")}
    />
  );
}

type TherapistProps = { screen: string; rest: string[]; above: ReactNode; settings: ReactNode };

const TABS: Tab[] = ["brief", "map", "answers"];

// #clients, #clients/SHARE/map, #invite and #settings
function OwnTherapist({ screen, rest, above, settings }: TherapistProps) {
  const [share = null, tab] = screen === "clients" ? rest : [];
  const linkTo = ({ share: to, tab: next, screen: other }: Place) =>
    to ? `#clients/${to}${next && next !== "brief" ? `/${next}` : ""}` : `#${other ?? "clients"}`;
  useEffect(() => {
    document.title = "Clients, Depth Map";
  }, []);
  return (
    <>
      {above}
      <TherapistApp
        open={share}
        tab={TABS.includes(tab as Tab) ? (tab as Tab) : "brief"}
        screen={screen === "invite" || screen === "settings" ? screen : "clients"}
        linkTo={linkTo}
        settings={settings}
      />
    </>
  );
}

type JournalProps = {
  journal: Journal;
  google: GoogleReturn;
  screen: string;
  item: string | null;
  onNewAccount: () => void;
  settings: ReactNode;
  children: ReactNode;
};

// the journal, for someone who has one
function OwnJournal({ journal, screen: wanted, item, onNewAccount, settings, children }: JournalProps) {
  const screen: Screen & (typeof SCREENS)[number]["id"] =
    SCREENS.find(({ id }) => id === wanted)?.id ?? "today";

  // someone who went to another screen while their answer was read comes back to the crisis lines
  const { reply, help } = journal;
  useEffect(() => {
    if (help || (reply && isSafeResponse(reply))) go("today");
  }, [reply, help]);

  // the made-up person as the visitor changed them on the example map, for its summary
  const [example, setExample] = useState<MapResponse | null>(null);
  // these two have nothing to show without the account
  const isLocked = journal.signedOut !== null && (screen === "answers" || screen === "summary");

  const screens: Record<(typeof SCREENS)[number]["id"], () => ReactNode> = {
    today: () => <Today journal={journal} onNewAccount={onNewAccount} />,
    map: () => (
      <MapView
        map={journal.map}
        error={journal.mapError}
        onAction={journal.change}
        onSummary={(map, madeUp) => {
          if (madeUp) setExample(map);
          go(madeUp ? "summary/example" : "summary");
        }}
      />
    ),
    answers: () => (
      <YourAnswers
        key={journal.token}
        entries={journal.entries}
        count={journal.me === null ? 0 : journal.me?.answers}
        picked={item}
        disabled={journal.busy !== null}
        onRead={journal.readEntries}
        onDeleted={journal.answersDeleted}
        onLost={journal.reload}
      />
    ),
    summary: () => <SummaryScreen own={journal.map} example={example} isExample={item === "example"} />,
    settings: () => settings,
  };

  return (
    <Shell screens={SCREENS} screen={screen} name={journal.shownName} answers={journal.me?.answers}>
      {children}
      {!isLocked && screens[screen]()}
    </Shell>
  );
}
