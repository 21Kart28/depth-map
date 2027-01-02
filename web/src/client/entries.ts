import type { MySharing, Share, StoredEntry, ThemeChoice } from "../api";
import { day } from "../kinds";
import codebook from "../labels.json";

// the client's own name for a theme, or the plain one
export const nameIn = (choices: ThemeChoice[]) => {
  const own = new Map(choices.map((choice) => [choice.id, choice.label]));
  return (id: string) => own.get(id) ?? (codebook as Record<string, string>)[id] ?? id;
};

// what the model found, unless the client sorted the answer themselves
export const themesOf = (entry: StoredEntry) => entry.own_themes ?? entry.analysis?.themes ?? [];

// Who can read an answer, and what the client can do about it.
// seen: the therapist can read it. held: a theme on it is not shared. bare: it has no theme.
// flagged: the danger check stopped it
export type Reach = "seen" | "can" | "held" | "bare" | "flagged";

export function reachOf(entry: StoredEntry, share: Share | undefined): Reach {
  if (!entry.analysis) return "flagged";
  if (share?.shown.includes(entry.id)) return "seen";
  const themes = themesOf(entry);
  if (themes.length === 0) return "bare";
  return unshared(themes, share).length > 0 ? "held" : "can";
}

export const sorterOf = (entry: { provider?: string }) => (entry.provider === "fake" ? "A keyword program" : "AI");

export const unshared = (themes: string[], share: Share | undefined) =>
  themes.filter((id) => !share?.themes.includes(id));

// The answers that were shared once and are hidden by a theme, and can be read again once all of these
// themes are shared
export const backWith = (themes: string[], entries: StoredEntry[], share: Share) =>
  entries.filter(
    (entry) =>
      share.released.includes(entry.id) &&
      !share.shown.includes(entry.id) &&
      themesOf(entry).every((id) => themes.includes(id)),
  );

// "Work or school, Friendships and Sleep"
export const list = (names: string[]) =>
  names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;

// a name at the end of a sentence. "Sam R." has its period already
export const asEnd = (name: string) => (name.endsWith(".") ? name : `${name}.`);

// what a client reads once their therapist ended it
export const endedBy = ({ therapist, ended_at }: MySharing["ended"][number]) =>
  `On ${day(ended_at)}, ${therapist} stopped getting your answers. This is only about this site, not about your sessions. If you wonder why, ask. Your answers stay with you.`;
