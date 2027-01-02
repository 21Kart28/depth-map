import type { ClientPage, PageAnswer } from "../api";

export const wordsIn = (text: string) => text.split(/\s+/).filter(Boolean).length;

// A long answer up to the end of a sentence, and how many words are left. Never cut inside one, or
// a "but I didn't" could go missing without a sign
export function cut(text: string, most: number): { start: string; left: number } {
  if (wordsIn(text) <= most) return { start: text, left: 0 };
  const sentences = text.match(/[^.!?]+(?:[.!?]+['"”’)]*\s*|$)/g) ?? [text];
  let start = sentences[0];
  for (const sentence of sentences.slice(1)) {
    if (wordsIn(start + sentence) > most) break;
    start += sentence;
  }
  return { start: start.trim(), left: wordsIn(text) - wordsIn(start) };
}

// the first sentences, with a sign that more follows. One that is too long ends after so many words
export function opening(text: string, most: number): string {
  const { start, left } = cut(text, most);
  const words = start.split(/\s+/);
  if (words.length > most) return `${words.slice(0, most).join(" ")} …`;
  return left ? `${start} …` : start;
}

export const themeOf = (page: ClientPage, id: string) => page.themes.find((theme) => theme.id === id);
export const labelOf = (page: ClientPage, id: string) => themeOf(page, id)?.label ?? id;

export const answersOf = (page: Pick<ClientPage, "answers">, ids: string[]): PageAnswer[] =>
  ids.flatMap((id) => page.answers.find((answer) => answer.id === id) ?? []);

// what the client marked an answer as, whatever the theme: "helped", "got in the way" or both
export function markOf(answer: PageAnswer): string {
  const marks = Object.values(answer.marks);
  const helped = marks.some((mark) => mark === "helped" || mark === "both");
  const hindered = marks.some((mark) => mark === "hindered" || mark === "both");
  return [helped && "helped", hindered && "got in the way"].filter(Boolean).join(" and ");
}

// the shape on the map for those words
export const kindOf = (mark: string) =>
  mark === "helped" ? "helped" : mark === "got in the way" ? "hindered" : "both";

export const more = (count: number, one: string, many = `${one}s`) =>
  `${count} ${count === 1 ? one : many}`;
