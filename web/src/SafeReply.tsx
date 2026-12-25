import type { CrisisHelp, SafeResponse } from "./api";

export function CrisisLines({ help }: { help: CrisisHelp }) {
  return (
    <>
      <p className="emergency">{help.emergency}</p>
      <p>{help.resources_intro}</p>
      <ul className="crisis-lines">
        {help.resources.map((resource) => (
          <li key={resource.name}>
            {resource.name}: {resource.contact}
          </li>
        ))}
      </ul>
    </>
  );
}

export function SafeReply({ reply }: { reply: SafeResponse }) {
  return (
    <section aria-label="Message" className="panel">
      {reply.paragraphs.map((paragraph) => (
        <p key={paragraph}>{paragraph}</p>
      ))}
      <CrisisLines help={reply} />
      <p>{reply.closing}</p>
    </section>
  );
}
