import type { Tab } from "../therapist/ClientPageView";

// #demo                  the first client's brief, as the therapist
// #demo/jonah/map        another client's map
// #demo/as/maya/today    a client's own pages
export type DemoSide = "therapist" | "client";

export type DemoAddress = {
  side: DemoSide;
  // the client's name in small letters, null where the address has none
  client: string | null;
  tab: Tab;
  // the rest of a client's address
  at: string;
};

const TABS: Tab[] = ["brief", "map", "answers"];

export function readDemo(hash: string): DemoAddress {
  const parts = hash.split("/").slice(1);
  if (parts[0] === "as") return { side: "client", client: parts[1] ?? null, tab: "brief", at: parts.slice(2).join("/") };
  const isTab = (part?: string) => TABS.includes(part as Tab);
  const client = parts[0] && !isTab(parts[0]) ? parts[0] : null;
  const tab = (client ? parts[1] : parts[0]) as Tab;
  return { side: "therapist", client, tab: isTab(tab) ? tab : "brief", at: "" };
}

export const therapistAt = (client: string, tab: Tab = "brief") =>
  `demo/${client.toLowerCase()}${tab === "brief" ? "" : `/${tab}`}`;

export const clientAt = (client: string, at = "") => `demo/as/${client.toLowerCase()}/${at}`;
