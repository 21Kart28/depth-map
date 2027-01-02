import type { Again, ClientPage, Effect, MapTheme, Moment, PageAnswer, ThemeKind } from "./api";
import codebook from "../../src/depthmap/data/codebook.json";
import sample from "./sample.json";

// A client's page as the server would send it, for tests: what is in it is counted here in the
// plainest way from a few answers

const NAMES: Record<string, [label: string, clinical: string, kind: ThemeKind]> = {
  "holding-back": ["Holding something back", "Unvoiced need or view", "pattern"],
  "putting-off-task": ["Putting things off", "Delaying a task", "pattern"],
  "work-or-school": ["Work or school", "Work or school", "area"],
  "went-well": ["Something that went well", "Positive event", "helped"],
  "own-contribution": ["Doing something that helped", "Helpful action by the client", "helped"],
  "self-criticism-after-mistake": ["Harsh self-talk after a mistake", "Self-critical thoughts after a mistake", "pattern"],
  "replaying-conversation": ["Replaying a conversation", "Repeated thinking about a conversation", "pattern"],
  "routine-and-sleep": ["Sleep and routine", "Sleep and daily routine", "area"],
  "naming-a-need": ["Asking for something directly", "Direct request", "helped"],
  reconsidering: ["Seeing it another way", "Reading an event differently", "helped"],
  friendships: ["Friendships", "Friendships", "area"],
  "getting-support": ["Getting help from someone", "Help received", "helped"],
  "wanting-change": ["Wanting something to change", "Stated wish for change", "change"],
  "reasons-to-stay": ["Reasons to keep things as they are", "Stated reasons against change", "change"],
  "self-kindness": ["Self-kindness", "Self-compassion", "helped"],
  "noticing-the-body": ["Noticing it in the body", "Body sensation with an emotion", "feeling"],
  "mixed-feelings": ["Mixed feelings", "Mixed emotions", "feeling"],
  "personal-value": ["What matters, and why", "Personal values", "change"],
  "anticipating-rejection": ["Expecting to be turned down", "Expected negative response", "pattern"],
  "caretaking-at-cost": ["Putting someone else first, at a cost", "Helping others at personal cost", "pattern"],
};

export type Given = {
  on: string;
  question?: string;
  text: string;
  themes: string[];
  asked?: string[];
  marks?: Record<string, Effect>;
  moment?: [wish: string, other: string, self: string];
  change?: string;
  sustain?: string;
};

const DAY = 86_400_000;
const OPPOSITE: Record<string, string> = { "holding-back": "naming-a-need" };

export function pageOf(given: Given[], more: Partial<ClientPage> = {}): ClientPage {
  const since = more.last_session_on === undefined ? "2026-12-19" : more.last_session_on;
  const answers = given.map((one, index): PageAnswer => {
    const moment = one.moment;
    return {
      id: `a${index + 1}`,
      created_at: `${one.on}T20:00:00Z`,
      question: one.question ?? "How did things go at work or school this week? Give one specific moment.",
      text: one.text,
      themes: one.themes,
      asked: one.asked ?? [],
      marks: one.marks ?? {},
      follow_up_to: null,
      moment: moment ? { wish: moment[0], response_of_other: moment[1], response_of_self: moment[2] } : null,
      sorted_by_client: false,
      change: one.change ?? null,
      sustain: one.sustain ?? null,
    };
  });
  const ids = [...new Set(answers.flatMap((answer) => answer.themes))];
  const themes = ids.map((id): MapTheme => {
    const own = answers.filter((answer) => answer.themes.includes(id));
    const turn = own.find(
      (answer, index) => index >= 2 && Date.parse(answer.created_at) - Date.parse(own[0].created_at) >= 14 * DAY,
    );
    return {
      id,
      label: NAMES[id]?.[0] ?? codebook.codes.find((code) => code.id === id)?.label ?? id,
      source: NAMES[id] ? "codebook" : "clinician",
      branch: codebook.codes.find((code) => code.id === id)?.branch ?? null,
      count: own.length,
      prompted_count: own.filter((answer) => answer.asked.includes(id)).length,
      first_seen: own[0].created_at,
      last_seen: own[own.length - 1].created_at,
      recurring_since: turn?.created_at ?? null,
      entry_ids: own.map((answer) => answer.id),
      co_occurring: [],
      contradicting_entry_ids: answers
        .filter((answer) => answer.themes.includes(OPPOSITE[id]))
        .map((answer) => answer.id),
      marks: Object.fromEntries(own.flatMap((answer) => (answer.marks[id] ? [[answer.id, answer.marks[id]]] : []))),
    };
  });
  const fresh = since ? answers.filter((answer) => answer.created_at.slice(0, 10) > since) : answers;
  const isArea = ({ theme }: Again) => NAMES[theme]?.[2] === "area";
  const again = themes
    .filter((theme) => theme.recurring_since)
    .sort((a, b) => b.count - a.count || a.prompted_count - b.prompted_count || (a.last_seen < b.last_seen ? 1 : -1))
    .map((theme): Again => {
      const marks = { helped: 0, hindered: 0, both: 0, neither: 0, unmarked: 0 };
      for (const id of theme.entry_ids) marks[theme.marks[id] ?? "unmarked"]++;
      return {
        theme: theme.id,
        count: theme.count,
        asked: theme.prompted_count,
        last_on: theme.last_seen,
        marks,
        answers: theme.entry_ids,
      };
    });
  return {
    share_id: "share-1",
    name: "Maya",
    made_up: true,
    last_session_on: since,
    next_session_on: "2027-01-08",
    agreed: "When someone asks for extra work, say “let me check” before answering.",
    agreed_at: "2026-12-19T18:00:00Z",
    agenda: "Carla wants an answer about the weekend job. I'd like to work out what I want before I give it.",
    agenda_at: "2027-01-01T18:00:00Z",
    themes: ids.map((id) => ({
      id,
      label: NAMES[id]?.[0] ?? codebook.codes.find((code) => code.id === id)?.label ?? id,
      clinical: NAMES[id]?.[1] ?? null,
      kind: NAMES[id]?.[2] ?? "pattern",
    })),
    answers,
    brief: {
      since,
      total: answers.length,
      first_on: answers[0]?.created_at ?? null,
      last_on: answers.at(-1)?.created_at ?? null,
      new: fresh.map((answer) => answer.id).reverse(),
      first_themes: since
        ? themes
            .filter((theme) => {
              const first = fresh.find((answer) => answer.id === theme.entry_ids[0]);
              return first && !first.asked.includes(theme.id);
            })
            .map((theme) => theme.id)
        : [],
      recurring: again.filter((row) => !isArea(row)),
      areas: again.filter(isArea),
      different: answers
        .flatMap((answer) =>
          Object.entries(answer.marks).flatMap(([theme, mark]) =>
            mark === "helped" ? [{ answer: answer.id, theme, why: "helped" as const }] : [],
          ),
        )
        .reverse(),
      moments: answers.filter((answer) => answer.moment).length,
      change: answers.filter((answer) => answer.change || answer.sustain).length,
    },
    map: {
      themes: themes.filter((theme) => theme.recurring_since),
      emerging: themes.filter((theme) => !theme.recurring_since),
      branches: sample.branches,
      moments: answers.map(
        (answer): Moment => ({
          entry_id: answer.id,
          created_at: answer.created_at,
          question_text: answer.question,
          text: answer.text,
          client_emotion: null,
          relational_episode: answer.moment,
          change_talk: answer.change,
          sustain_talk: answer.sustain,
        }),
      ),
      links: ids.includes("replaying-conversation")
        ? [
            {
              source: "holding-back",
              target: "replaying-conversation",
              label: "then I go over it all night",
              drawn_at: "2026-11-26T20:00:00Z",
            },
          ]
        : [],
    },
    version: "1",
    ...more,
  };
}

const HELD = "Think of one recent moment you held something back with someone. What did you want to say, and what did you say instead?";
const MISTAKE = "Think of a mistake from this week. What was the first sentence that went through your head, and what did you do in the next few minutes?";
const PUT_OFF = "Pick one thing you put off this week. At the moment you would have started it, what did you do instead?";

// Maya, a made-up client, with the answers she shares
export const MAYA: Given[] = [
  { on: "2026-11-03", question: PUT_OFF, asked: ["putting-off-task"], themes: ["putting-off-task"], marks: { "putting-off-task": "hindered" }, text: "The invoice for the poster job has been due since Monday. I opened the template, changed the font twice and then went through old photos on my phone." },
  { on: "2026-11-07", themes: ["work-or-school", "went-well"], asked: ["work-or-school"], text: "Carla showed my layout to the client on Tuesday and they picked it over the other two. She told me in the hallway on her way to lunch." },
  { on: "2026-11-11", question: MISTAKE, asked: ["self-criticism-after-mistake"], themes: ["self-criticism-after-mistake"], text: "I sent the printer a file with the old logo on it. My first thought was 'you can't be trusted with anything', and I checked every other file in the folder before I told Carla." },
  { on: "2026-11-15", themes: ["holding-back", "friendships"], text: "Jo asked me to be there at six to set up for her party. I wanted to come later, and I said no problem and left work early." , moment: ["To come later", "Asked me to be there at six", "Said no problem and left work early"] },
  { on: "2026-11-20", question: PUT_OFF, asked: ["putting-off-task"], themes: ["putting-off-task"], text: "The portfolio again. I sat down at seven, made tea, and then sorted the folders on my desktop by color." },
  { on: "2026-11-25", themes: ["replaying-conversation", "holding-back", "work-or-school"], marks: { "holding-back": "hindered" }, moment: ["Ben to say what he meant", "Called my colors very safe", "Nodded and wrote it down"], text: "Ben said my colors were 'very safe' in the review. I wanted to ask what he meant and I nodded and wrote it down. I heard him say it all the way home and again while I brushed my teeth." },
  { on: "2026-11-29", themes: ["holding-back"], text: "The neighbor's music again. I had my shoes on to go up and say something, and then I put my headphones in." },
  { on: "2026-12-04", themes: ["went-well", "own-contribution", "work-or-school"], asked: ["went-well", "own-contribution"], marks: { "own-contribution": "helped" }, text: "The pitch on Thursday went well. I'd printed the boards the day before, so when the projector wouldn't start I had something to hold up." },
  { on: "2026-12-07", themes: ["routine-and-sleep"], asked: ["routine-and-sleep"], text: "I was up until two three nights in a row redoing the portfolio cover, and I skipped breakfast each time. The week before I was in bed by eleven thirty." },
  { on: "2026-12-10", themes: ["holding-back", "work-or-school"], text: "Carla moved my deadline up by two days. I wanted to tell her that's the weekend I'd kept free, and I said it was fine.", moment: ["To say I had kept that weekend free", "Moved my deadline up by two days", "Said it was fine"] },
  { on: "2026-12-13", themes: ["self-criticism-after-mistake"], question: MISTAKE, asked: ["self-criticism-after-mistake"], text: "I left the wrong price on a slide. 'Of course you did' was the first sentence. I fixed it in the break and then read the other slides twice." },
  { on: "2026-12-16", themes: ["wanting-change", "reasons-to-stay"], asked: ["wanting-change", "reasons-to-stay", "mixed-feelings"], change: "I want my Saturdays back for the portfolio.", sustain: "But the extra money covers my train pass, and I like that Carla asks me first.", text: "The weekend jobs. I want my Saturdays back for the portfolio. But the extra money covers my train pass, and I like that Carla asks me first." },
  { on: "2026-12-18", question: PUT_OFF, asked: ["putting-off-task"], themes: ["putting-off-task", "own-contribution"], marks: { "own-contribution": "helped" }, text: "The invoice for the second poster job. I left it until Friday again, then set a timer for ten minutes and sent it before the timer went." },
  { on: "2026-12-21", question: HELD, asked: ["holding-back"], themes: ["holding-back", "friendships"], moment: ["Somewhere we can hear each other", "Picked the loud place again", "Said sounds good"], text: "Jo picked the loud place for dinner again. I wanted to say I'd like somewhere we can hear each other, and I said sounds good." },
  { on: "2026-12-24", themes: ["naming-a-need", "went-well", "work-or-school"], asked: ["naming-a-need", "went-well"], marks: { "naming-a-need": "helped" }, moment: ["Ben's feedback in writing before the review", "Said fair enough and sent three lines", "Told Ben directly"], text: "I told Ben I need his feedback written down before the review, not in the room in front of everyone. He said fair enough and sent me three lines the night before." },
  { on: "2026-12-26", themes: ["getting-support"], moment: ["Theo to ask how I was", "Asked, and said he would take Mom to the eye clinic", "Said yes before he'd finished"], text: "Theo called on Sunday. I wanted him to ask how I was before he got to Mom, and he did. He said he'd take her to the eye clinic on Tuesday, and I said yes before he'd finished." },
  { on: "2026-12-28", question: MISTAKE, asked: ["self-criticism-after-mistake"], themes: ["self-criticism-after-mistake", "reconsidering"], text: "I spelled a client's name wrong in an email. 'Idiot' was the first word. I sent a one-line correction, and when I read the thread again after lunch it was one letter and she hadn't even mentioned it." },
  { on: "2026-12-31", question: HELD, asked: ["holding-back"], themes: ["holding-back", "work-or-school"], moment: ["To say I'm already behind", "Asked me to take the weekend job as well", "Said I'd look at my calendar"], text: "Carla asked if I could take the weekend job as well. I wanted to say I'm already behind, and I said I'd look at my calendar." },
];

// as many answers as a test needs, spread over half a year, the same ones every time
export function manyAnswers(count: number): Given[] {
  const ids = Object.keys(NAMES);
  return Array.from({ length: count }, (_, index): Given => {
    const on = new Date(Date.UTC(2026, 11, 31) - (count - 1 - index) * 3 * DAY).toISOString().slice(0, 10);
    const first = ids[(index * index * 7 + index) % ids.length % (index % 3 ? 8 : ids.length)];
    const second = ids[(index * 5 + 2) % ids.length];
    return {
      on,
      text: `Made-up answer ${index + 1}. ${"It has a few more words in it. ".repeat(1 + (index % 5))}`.trim(),
      themes: [...new Set([first, second])],
      marks: index % 4 === 0 ? { [first]: index % 8 ? "helped" : "hindered" } : {},
    };
  });
}
