import type { ClientRow } from "../api";
import { day } from "../kinds";

// the clients that can be opened: the next session first, then by name. Nothing in the list says who
// is doing worse
export function inOrder(clients: ClientRow[]): ClientRow[] {
  const next = (client: ClientRow) => client.next_session_on ?? "9999";
  return clients
    .filter((client) => client.state !== "stopped")
    .sort((a, b) => next(a).localeCompare(next(b)) || a.name.localeCompare(b.name));
}

function newsOf(client: ClientRow): string {
  if (client.state === "nothing_shared") return "nothing shared";
  return client.new_answers ? `${client.new_answers} new` : "";
}

type Props = {
  clients: ClientRow[];
  open: string | null;
  linkTo: (share: string) => string;
};

export function Clients({ clients, open, linkTo }: Props) {
  return (
    <ul className="clients">
      {inOrder(clients).map((client) => (
        <li key={client.share_id}>
          <a href={linkTo(client.share_id)} aria-current={client.share_id === open ? "page" : undefined}>
            <span className="client-name">{client.name}</span>{" "}
            <span>{client.next_session_on ? `Next ${day(client.next_session_on)}` : "No date"}</span>{" "}
            <span>{newsOf(client)}</span>
          </a>
        </li>
      ))}
      {clients
        .filter((client) => client.state === "stopped")
        .map((client) => (
          <li key={client.share_id} className="stopped">
            {client.name} no longer shares with you, since {day(client.stopped_on!)}.
          </li>
        ))}
    </ul>
  );
}
