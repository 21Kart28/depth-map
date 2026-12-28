import type { Effect, MapTheme, Moment } from "./api";

// what a theme did for the person in one answer. Only they can say, so it starts unmarked
export type Kind = Effect | "unmarked";

export const EFFECTS: { effect: Effect; label: string }[] = [
  { effect: "helped", label: "Helped" },
  { effect: "hindered", label: "Got in the way" },
  { effect: "both", label: "Both" },
  { effect: "neither", label: "Neither" },
];

export const KINDS: { kind: Kind; label: string }[] = [
  ...EFFECTS.map(({ effect, label }) => ({ kind: effect, label })),
  { kind: "unmarked", label: "Not marked" },
];

export const kindOf = (theme: MapTheme, entryId: string): Kind =>
  theme.marks[entryId] ?? "unmarked";

export const isRecurring = (theme: MapTheme, asOf: string) =>
  theme.recurring_since !== null && theme.recurring_since <= asOf;

// "Oct 29: Work or school has now come up in 3 answers over 31 days."
export function cameBack(themes: MapTheme[], moment: Moment, shown: Map<string, Moment>): string {
  const parts = themes
    .filter((theme) => theme.recurring_since === moment.created_at)
    .map((theme) => {
      const dates = theme.entry_ids.flatMap((id) => shown.get(id)?.created_at ?? []);
      const until = dates.filter((date) => date <= moment.created_at);
      const days = Math.floor((Date.parse(moment.created_at) - Date.parse(dates[0])) / 86_400_000);
      return `${theme.label} has now come up in ${answers(until.length)} over ${days} days.`;
    });
  return `${day(moment.created_at)}: ${parts.join(" ")}`;
}

// the API lists a pair from 3 shared answers on; as of an earlier date there may be fewer
export const togetherWith = (theme: MapTheme, shown: Map<string, Moment>) =>
  theme.co_occurring
    .map((other) => ({ id: other.id, shared: other.entry_ids.flatMap((id) => shown.get(id) ?? []) }))
    .filter((other) => other.shared.length >= 3);

export function day(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export const answers = (count: number) => (count === 1 ? "1 answer" : `${count} answers`);

// "1 helped, 2 not marked"
export const marked = (theme: MapTheme, ids: string[]) =>
  KINDS.map(({ kind, label }) => ({ label, count: ids.filter((id) => kindOf(theme, id) === kind).length }))
    .filter((part) => part.count > 0)
    .map((part) => `${part.count} ${part.label.toLowerCase()}`)
    .join(", ");
