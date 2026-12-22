import type { SafeResponse } from "./api";

export function SafeReply({ reply }: { reply: SafeResponse }) {
  return (
    <section aria-label="Message" className="safe-reply">
      {reply.paragraphs.map((paragraph) => (
        <p key={paragraph}>{paragraph}</p>
      ))}
      <p>
        <strong>{reply.emergency}</strong>
      </p>
      <p>{reply.resources_intro}</p>
      <ul>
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
