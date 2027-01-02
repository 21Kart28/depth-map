// the start of a text, cut between two words
export const short = (text: string, most: number) =>
  text.length <= most ? text : `${text.slice(0, most).replace(/\s+\S*$/, "")}...`;
