import type { MapLink, MapResponse, Moment } from "../api";
import { type Kind, isRecurring, kindOf } from "../kinds";

// a theme as the map draws it: the answers it is in, oldest first, and what each one was marked as
export type Place = {
  id: string;
  label: string;
  area: string | null;
  moments: Moment[];
  marks: Kind[];
  // came up in at least 3 answers over at least 14 days
  isRecurring: boolean;
  // how many of the answers are from after the last session
  fresh: number;
};

// two themes that came up in the same answer, and the ids of the answers
export type Pair = { ids: [string, string]; answers: string[] };

export type Scene = { places: Place[]; pairs: Pair[]; links: MapLink[]; moments: Moment[] };

const NONE: Set<string> = new Set();

// the map as of the newest of these answers. The places come in the order in which lists name them
export function sceneOf(map: MapResponse, fresh = NONE, moments = map.moments): Scene {
  const shown = new Map(moments.map((moment) => [moment.entry_id, moment]));
  const asOf = moments.at(-1)?.created_at ?? "";
  const places = [...map.themes, ...map.emerging]
    .map((theme): Place => {
      const own = theme.entry_ids.flatMap((id) => shown.get(id) ?? []);
      return {
        id: theme.id,
        label: theme.label,
        area: theme.branch,
        moments: own,
        marks: own.map((moment) => kindOf(theme, moment.entry_id)),
        isRecurring: isRecurring(theme, asOf),
        fresh: own.filter((moment) => fresh.has(moment.entry_id)).length,
      };
    })
    .filter((place) => place.moments.length > 0)
    .sort(
      (a, b) =>
        Number(b.isRecurring) - Number(a.isRecurring) ||
        b.moments.length - a.moments.length ||
        lastOn(b).localeCompare(lastOn(a)) ||
        a.id.localeCompare(b.id),
    );
  const ids = new Set(places.map((place) => place.id));
  const links = map.links.filter((link) => ids.has(link.source) && ids.has(link.target));
  return { places, pairs: pairsOf(places, moments), links, moments };
}

// every two themes that are in one answer together, the most answers first
function pairsOf(places: Place[], moments: Moment[]): Pair[] {
  const pairs = new Map<string, Pair>();
  for (const { entry_id } of moments) {
    const ids = places.filter((place) => place.moments.some((moment) => moment.entry_id === entry_id)).map(({ id }) => id).sort();
    ids.forEach((a, index) => {
      for (const b of ids.slice(index + 1)) {
        const pair = pairs.get(`${a} ${b}`) ?? { ids: [a, b], answers: [] };
        pair.answers.push(entry_id);
        pairs.set(`${a} ${b}`, pair);
      }
    });
  }
  return [...pairs.values()].sort((a, b) => b.answers.length - a.answers.length || a.ids.join().localeCompare(b.ids.join()));
}

export const firstOn = (place: Place) => place.moments[0].created_at;
export const lastOn = (place: Place) => place.moments[place.moments.length - 1].created_at;

// an answer marked as both counts on both sides
export const count = (place: Place, kind: "helped" | "hindered") =>
  place.marks.filter((mark) => mark === kind || mark === "both").length;

type Kinds = { kind: (id: string) => string | null };
export type List = { title: string; places: Place[] };

// The themes as every list has them: what came up again with the most answers first, then the areas
// of life, where something happens and which are no pattern in themselves, and then all others
export function inLists(places: Place[], { kind }: Kinds): List[] {
  const byCount = (a: Place, b: Place) =>
    b.moments.length - a.moments.length || lastOn(b).localeCompare(lastOn(a)) || a.label.localeCompare(b.label);
  const again = places.filter((place) => place.isRecurring).sort(byCount);
  const rest = places.filter((place) => !place.isRecurring).sort(byCount);
  const isOften = rest.some((place) => place.moments.length > 2);
  return [
    { title: "Came up again", places: again.filter((place) => kind(place.id) !== "area") },
    { title: "Areas of life", places: again.filter((place) => kind(place.id) === "area") },
    { title: isOften ? "Not recurring" : "Came up once or twice", places: rest },
  ].filter((list) => list.places.length > 0);
}
