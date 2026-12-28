const LINKS: Record<string, string> = {
  "988lifeline.org": "https://988lifeline.org",
  "findahelpline.com": "https://findahelpline.com",
  "1-800-799-7233": "tel:18007997233",
  "1-800-422-4453": "tel:18004224453",
  "741741": "sms:741741",
  "88788": "sms:88788",
  "911": "tel:911",
  "988": "tel:988",
};
// 988lifeline.org is before 988, or only its number would be a link
const KNOWN =
  /(988lifeline\.org|findahelpline\.com|1-800-799-7233|1-800-422-4453|741741|88788|911|988)/;

// the same words, with the crisis numbers and sites as links
export function Linked({ text }: { text: string }) {
  return text.split(KNOWN).map((part, index) =>
    LINKS[part] ? (
      <a key={index} href={LINKS[part]}>
        {part}
      </a>
    ) : (
      part
    ),
  );
}
