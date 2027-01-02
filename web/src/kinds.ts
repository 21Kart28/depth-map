import type { Effect, MapTheme } from "./api";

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

// a date without a time, as of a session, would be midnight in London and the day before in the US
const dateOf = (iso: string) => new Date(iso.length === 10 ? `${iso}T12:00` : iso);

export const day = (iso: string) =>
  dateOf(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });

export const dayAndYear = (iso: string) =>
  dateOf(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });

export const answers = (count: number) => (count === 1 ? "1 answer" : `${count} answers`);
