import type { Kind } from "./kinds";

// one answer. Each kind has its own shape, so the color is never the only difference
export function Bead({ kind }: { kind: Kind }) {
  return (
    <svg className={`bead ${kind}`} viewBox="-8 -8 16 16" aria-hidden="true">
      {kind === "helped" && <circle r="5.5" />}
      {kind === "hindered" && <path d="M0-6.75L6.75 0L0 6.75L-6.75 0Z" />}
      {kind === "both" && (
        <>
          <path className="helped" d="M0-5.5A5.5 5.5 0 0 0 0 5.5Z" />
          <path className="hindered" d="M0-6.75L6.75 0L0 6.75Z" />
        </>
      )}
      {kind === "neither" && <path d="M-5 0H5" />}
      {kind === "unmarked" && <circle r="4.25" />}
    </svg>
  );
}
