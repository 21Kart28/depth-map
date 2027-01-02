import { useEffect, useRef, useState } from "react";
import { ClientApp } from "../client/ClientApp";
import { useClient } from "../client/useClient";
import { go, useHash } from "../shell/address";
import { TherapistApp } from "../therapist/TherapistApp";
import { clientAt, readDemo, therapistAt } from "./address";
import { DemoBar } from "./DemoBar";
import { DemoContext, useDemo, useWorld } from "./useWorld";

// A made-up therapist and her clients. The visitor looks at either side, and what they do on one
// shows on the other
export function DemoApp() {
  const demo = useWorld();
  const { side, client, tab, at } = readDemo(useHash());
  const { names, pages } = demo.world;
  const everyone = Object.entries(names).map(([share, name]) => ({ share, name }));
  // the client the address names, or the one that was open last, or the first
  const last = useRef(everyone[0]);
  const named = everyone.find(({ name }) => name.toLowerCase() === client);
  if (named) last.current = named;
  const open = named ?? last.current;
  // the answer a visitor just shared, to be found again on the therapist's page
  const [marked, setMarked] = useState<string | null>(null);

  useEffect(() => {
    if (side === "therapist") document.title = "The demo, Depth Map";
  }, [side]);

  // the other side starts at its top, and a reader of the screen hears where they are
  const before = useRef(side);
  useEffect(() => {
    if (before.current === side) return;
    before.current = side;
    window.scrollTo(0, 0);
  }, [side]);

  useEffect(() => {
    if (side !== "therapist" || !marked) return;
    const answer = document.querySelector(`[data-answer="${marked}"]`);
    answer?.setAttribute("data-ringed", "");
    answer?.scrollIntoView({ block: "nearest" });
  }, [side, marked, pages[open.share]]);

  function see(entryId: string) {
    setMarked(entryId);
    go(therapistAt(open.name));
  }

  return (
    <DemoContext value={demo}>
      <div className="demo">
        <DemoBar
          side={side}
          client={open.name}
          onSide={(next) => {
            setMarked(null);
            go(next === "client" ? clientAt(open.name) : therapistAt(open.name, tab));
          }}
        />
        {side === "client" ? (
          // another client is another person, with nothing of the one before
          <DemoClient key={`${open.name} ${demo.round}`} name={open.name} at={at} onSee={see} />
        ) : (
          <TherapistApp
            open={pages[open.share] && (named || !isPhone()) ? open.share : null}
            tab={tab}
            screen="clients"
            linkTo={({ share, tab: next }) => `#${share ? therapistAt(names[share], next) : "demo/clients"}`}
            settings={null}
          />
        )}
      </div>
    </DemoContext>
  );
}

// there the list of clients is a screen of its own
const isPhone = () => window.matchMedia?.("(max-width: 47.99rem)").matches && location.hash === "#demo/clients";

type ClientProps = { name: string; at: string; onSee: (entryId: string) => void };

function DemoClient({ name, at, onSee }: ClientProps) {
  const { world, askAs, setMine, setPage, dropPage } = useDemo()!;
  const client = useClient({
    ask: askAs(name),
    mine: world.mine[name],
    setMine: (change) => setMine(name, change),
    onShared: (share, page) => (page ? setPage(share, page) : dropPage(share, "client")),
    // the demo starts again by itself
    onSignedOut: () => {},
  });
  return <ClientApp client={client} name={name} base={clientAt(name)} at={at} onSee={onSee} />;
}

