import type { Ref } from "react";
import type { CrisisHelp, SafeResponse } from "./api";
import { Linked } from "./Linked";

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

type Props = { reply: SafeResponse; ref?: Ref<HTMLElement> };

export function SafeReply({ reply, ref }: Props) {
  return (
    <section aria-label="Message" className="panel" ref={ref} tabIndex={-1}>
      {reply.paragraphs.map((paragraph) => (
        <p key={paragraph}>{paragraph}</p>
      ))}
      <CrisisLines help={reply} />
      <p>{reply.closing}</p>
    </section>
  );
}
