import { type ReactNode, useEffect, useState } from "react";
import { askAsMe } from "../api";
import type { Mine } from "../demo/world";
import { ClientApp } from "./ClientApp";
import { useClient } from "./useClient";

type Props = {
  name: string | null;
  at: string;
  settings: ReactNode;
  // the account as the server has it now
  onRefresh: () => void;
  children?: ReactNode;
};

// a client with an account of their own
export function OwnClient({ name, at, settings, onRefresh, children }: Props) {
  const [mine, setMine] = useState<Mine | null>(null);
  const client = useClient({
    ask: askAsMe,
    mine,
    setMine: (change) => setMine((now) => now && change(now)),
    onRead: setMine,
    onSignedOut: onRefresh,
  });
  // the settings say how many answers there are, and what is deleted with them
  const isSettings = at.startsWith("settings");
  useEffect(() => {
    if (isSettings) onRefresh();
  }, [isSettings]);
  return (
    <ClientApp client={client} name={name} at={at} settings={settings}>
      {children}
    </ClientApp>
  );
}
