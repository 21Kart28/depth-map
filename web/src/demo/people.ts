import { type DemoPeople, newDemo } from "../api";

// for this tab only, and apart from the visitor's own session, which the demo never reads
const KEY = "depthmap-demo";

// What a reload finds. Anything but a therapist and clients with a token each counts as nothing: a
// person without a token would ask with the visitor's own session
function kept(): DemoPeople | null {
  try {
    const people = JSON.parse(sessionStorage.getItem(KEY)!);
    const tokens = [people.therapist, ...people.clients].map((person) => person.token);
    const isWhole = people.prefix && tokens.every((token) => token && typeof token === "string");
    return isWhole ? people : null;
  } catch {
    return null;
  }
}

let asked: Promise<DemoPeople> | null = null;

// the made-up people of this visitor. Asked for once, and again after a failure
export function livePeople(): Promise<DemoPeople> {
  if (asked) return asked;
  const before = kept();
  const mine = before
    ? Promise.resolve(before)
    : newDemo().then((people) => {
        sessionStorage.setItem(KEY, JSON.stringify(people));
        return people;
      });
  asked = mine;
  mine.catch(() => {
    if (asked === mine) asked = null;
  });
  return mine;
}

// the server no longer takes their tokens, which last a day
export function forgetPeople() {
  sessionStorage.removeItem(KEY);
  asked = null;
}

export const tokenOf = (people: DemoPeople, who: string) =>
  [people.therapist, ...people.clients].find((person) => person.name === who)!.token;
