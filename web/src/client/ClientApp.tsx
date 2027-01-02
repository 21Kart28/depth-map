import "./client.css";
import type { ReactNode } from "react";
import { CLIENT_SCREENS, SETTINGS } from "../shell/address";
import { Shell } from "../shell/Shell";
import { Waiting } from "../Waiting";
import { Answers } from "./Answers";
import { Preview } from "./Preview";
import { Sharing } from "./Sharing";
import { Today } from "./Today";
import type { Client } from "./useClient";

type Props = {
  client: Client;
  name: string | null;
  // what comes before a screen in the address, and the rest of the address
  base?: string;
  at: string;
  // none in the demo
  settings?: ReactNode;
  onSee?: (entryId: string) => void;
  // what stands above every screen
  children?: ReactNode;
};

type Id = (typeof CLIENT_SCREENS)[number]["id"] | "settings";

// the three screens of someone who answers for their therapist
export function ClientApp({ client, name, base = "", at, settings, onSee, children }: Props) {
  const [first, item = null] = at.split("/");
  const screens = settings ? [...CLIENT_SCREENS, SETTINGS] : CLIENT_SCREENS;
  const screen: Id = screens.find(({ id }) => id === first)?.id ?? "today";

  const show: Record<Id, () => ReactNode> = {
    today: () => <Today client={client} onSee={onSee} />,
    answers: () => <Answers client={client} base={base} picked={item} />,
    sharing: () =>
      item === "page" ? (
        <Preview client={client} base={base} />
      ) : (
        <Sharing client={client} base={base} settings={settings ? "#settings" : undefined} />
      ),
    settings: () => settings,
  };

  return (
    <Shell screens={screens} screen={screen} base={base} name={name} answers={client.mine?.entries.length}>
      {children}
      {client.mine || screen === "settings" ? (
        show[screen]()
      ) : client.loadError ? (
        <div className="empty">
          <p role="alert" className="error">
            {client.loadError}
          </p>
          <button type="button" className="outlined" onClick={client.retry}>
            Try again
          </button>
        </div>
      ) : (
        <div role="status" className="waiting">
          <Waiting what="account" />
        </div>
      )}
    </Shell>
  );
}
