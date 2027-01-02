import type { Ref } from "react";
import type { CrisisHelp, SafeResponse } from "./api";
import { Linked } from "./Linked";
import { ReadAloud } from "./voice";

// first, and large: whoever needs them should not have to read anything before
export function CallButtons() {
  return (
    <div className="calls">
      <a href="tel:911">Call 911</a>
      <a href="tel:988">Call 988</a>
      <a href="sms:988">Text 988</a>
    </div>
  );
}

export function CrisisLines({ help }: { help: CrisisHelp }) {
  return (
    <>
      <p className="emergency">
        <Linked text={help.emergency} />
      </p>
      <p>{help.resources_intro}</p>
      <ul className="crisis-lines">
        {help.resources.map((resource) => (
          <li key={resource.name}>
            {resource.name}: <Linked text={resource.contact} />
          </li>
        ))}
      </ul>
    </>
  );
}

// the whole reply as one text, for the button that reads it out. It never starts by itself: the
// person someone is afraid of may be in the room
const spoken = ({ paragraphs, emergency, resources_intro, resources, closing }: SafeResponse, note = "") =>
  [
    note,
    ...paragraphs,
    emergency,
    resources_intro,
    ...resources.map(({ name, contact }) => `${name}: ${contact}.`),
    closing,
  ]
    .join(" ")
    .trim();

// note: what became of the text, which stands before the fixed words. isTalking: the microphone is
// on and would hear the page read
type Props = { reply: SafeResponse; note?: string; isTalking?: boolean; ref?: Ref<HTMLElement> };

export function SafeReply({ reply, note, isTalking, ref }: Props) {
  return (
    <section aria-label="Message" className="message" ref={ref} tabIndex={-1}>
      <CallButtons />
      <div className="message-text">
        {note && <p className="not-sent">{note}</p>}
        {reply.paragraphs.map((paragraph) => (
          <p key={paragraph}>{paragraph}</p>
        ))}
        <CrisisLines help={reply} />
        <p>{reply.closing}</p>
      </div>
      <ReadAloud text={spoken(reply, note)} disabled={isTalking} />
    </section>
  );
}
