import type { ClientPage, MapResponse, ThemeKind } from "../api";
import { answers } from "../kinds";
import { type Place, count } from "./scene";

// whose map it is, and who reads it
export type Subject = {
  map: MapResponse;
  // the client's name for a therapist, null for someone who reads their own answers
  name: string | null;
  fresh: Set<string>;
  since: string | null;
  areas: Record<string, string>;
  // what the theme is called in practice, where that is another name
  clinical: (id: string) => string | null;
  kind: (id: string) => ThemeKind | null;
  // how many of the theme's answers came after a question that asks about it
  asked: (place: Place) => number;
  // whether the question of this answer asks about one of these themes, and null where that is not known
  askedIn: ((entryId: string, ids: string[]) => boolean) | null;
};

export function subjectOfPage(page: ClientPage): Subject {
  const themes = new Map(page.themes.map((theme) => [theme.id, theme]));
  const asked = new Map(page.answers.map((answer) => [answer.id, answer.asked]));
  return {
    map: page.map,
    name: page.name,
    fresh: new Set(page.brief.since ? page.brief.new : []),
    since: page.brief.since,
    areas: Object.fromEntries(page.map.branches.map(({ id, label, clinical }) => [id, clinical ?? label])),
    clinical: (id) => themes.get(id)?.clinical ?? null,
    kind: (id) => themes.get(id)?.kind ?? null,
    asked: (place) =>
      place.moments.filter((moment) => asked.get(moment.entry_id)?.includes(place.id)).length,
    askedIn: (entryId, ids) => ids.some((id) => asked.get(entryId)?.includes(id)),
  };
}

export function subjectOfMap(map: MapResponse, areas: Record<string, string>): Subject {
  const themes = new Map([...map.themes, ...map.emerging].map((theme) => [theme.id, theme]));
  return {
    map,
    name: null,
    fresh: new Set(),
    since: null,
    areas,
    clinical: () => null,
    kind: () => null,
    // the server counts them for all answers, and not for the ones up to an earlier day
    asked: (place) => {
      const theme = themes.get(place.id);
      return theme && theme.count === place.moments.length ? theme.prompted_count : 0;
    },
    askedIn: null,
  };
}

// "4 of the 6 came after a question that asks about it."
export function askedWords(asked: number, total: number): string {
  if (asked === 0) return "";
  if (total === 1) return "It came after a question that asks about it.";
  if (asked === total) return `All ${total} came after a question that asks about it.`;
  return `${asked} of the ${total} came after a question that asks about it.`;
}

// "3 answers mention both: all 3 with Harsh self-talk, and 3 of the 9 with Work or school. For 2 of them,
// the question asked about one of the two." A reader takes a line for a cause unless the page says otherwise
export function bothWords([a, b]: [Place, Place], both: string[], askedIn: Subject["askedIn"]): string {
  const of = ({ label, moments }: Place) =>
    both.length === moments.length
      ? `${both.length === 1 ? "the only one" : `all ${both.length}`} with ${label}`
      : `${both.length} of the ${moments.length} with ${label}`;
  const asked = askedIn ? both.filter((id) => askedIn(id, [a.id, b.id])).length : 0;
  const which = both.length === 1 ? "There" : asked === both.length ? "For all of them" : `For ${asked} of them`;
  return [
    `${both.length === 1 ? "1 answer mentions" : `${both.length} answers mention`} both: ${of(a)}, and ${of(b)}.`,
    asked > 0 && `${which}, the question asked about one of the two.`,
    "It does not say that one leads to the other.",
  ]
    .filter(Boolean)
    .join(" ");
}

// "Maya marked 2 as helped and 1 as got in the way. 3 are not marked."
export function markWords(place: Place, name: string | null): string {
  const [helped, hindered] = [count(place, "helped"), count(place, "hindered")];
  const open = place.marks.filter((mark) => mark === "unmarked").length;
  const parts = [helped && `${helped} as helped`, hindered && `${hindered} as got in the way`].filter(Boolean);
  if (!parts.length) return "";
  const rest = open ? ` ${open === 1 ? "1 is" : `${open} are`} not marked.` : "";
  return `${name ?? "You"} marked ${parts.join(" and ")}.${rest}`;
}

export function placeWords(place: Place): string {
  const many = answers(place.moments.length);
  const fresh = place.fresh ? `, ${place.fresh} new since the last session` : "";
  return `${place.label}: ${many}${fresh}. ${place.isRecurring ? "Recurring." : "Not recurring."}`;
}
