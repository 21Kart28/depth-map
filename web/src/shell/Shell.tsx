import type { ReactNode } from "react";
import { accountName } from "../google";
import { type Screen, TITLE, useArrival } from "./address";
import { CrisisButton } from "./Crisis";

type Props = {
  screens: readonly { id: Screen; name: string }[];
  screen: Screen;
  // what comes before a screen in the address, for the demo
  base?: string;
  // who is here. null for someone without an account
  name: string | null;
  answers?: number;
  children: ReactNode;
};

const today = () =>
  new Date().toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });

// the sidebar, which a phone has along the bottom, and the bar on top of every screen
export function Shell({ screens, screen, base = "", name, answers, children }: Props) {
  const title = screens.find(({ id }) => id === screen)!.name;
  useArrival(title);
  // the settings are a part of it, so a phone needs no tab for them
  const hasSharing = screens.some(({ id }) => id === "sharing");

  const link = (to: Props["screens"][number]) => (
    <a
      key={to.id}
      href={`#${base}${to.id}`}
      data-to={to.id}
      aria-current={to.id === screen ? "page" : undefined}
      // the summary has no tab of its own on a phone
      data-within={to.id === "map" && screen === "summary" ? "" : undefined}
    >
      {to.name}{" "}
      {to.id === "answers" && answers ? <span className="count">{answers}</span> : null}
    </a>
  );

  return (
    <div className="app">
      <nav className={hasSharing ? "side tabs three" : "side tabs"} aria-label="Screens">
        <p className="brand">Depth Map</p>
        {screens.filter(({ id }) => id !== "settings").map(link)}
        <div className="foot">
          <p className="who">{name ? accountName(name) : "Guest"}</p>
          {screens.filter(({ id }) => id === "settings").map(link)}
        </div>
      </nav>
      <div className="pane">
        <header>
          <h1 id={TITLE} tabIndex={-1}>
            {title}
          </h1>
          {screen === "today" && <p className="note">{today()}</p>}
          {/* the demo has it in the line above */}
          {!base && <CrisisButton />}
        </header>
        <main className={`screen-${screen}`}>{children}</main>
      </div>
    </div>
  );
}
