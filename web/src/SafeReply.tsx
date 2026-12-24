import type { SafeResponse } from "./api";

export function SafeReply({ reply }: { reply: SafeResponse }) {
  return (
    <section aria-label="Message" className="panel">
      {reply.paragraphs.map((paragraph) => (
        <p key={paragraph}>{paragraph}</p>
      ))}
      <p className="emergency">{reply.emergency}</p>
      <p>{reply.resources_intro}</p>
      <ul className="crisis-lines">
        {reply.resources.map((resource) => (
          <li key={resource.name}>
            {resource.name}: {resource.contact}
          </li>
        ))}
      </ul>
      <p>{reply.closing}</p>
    </section>
  );
}
