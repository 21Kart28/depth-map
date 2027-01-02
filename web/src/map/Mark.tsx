import type { Kind } from "../kinds";

// What an answer was marked as. Each has a shape of its own, so the color is never the only
// difference. It goes into an SVG, around its middle
export function MarkShape({ kind, size }: { kind: Kind; size: number }) {
  const wide = size * 1.5;
  size *= 1.25;
  if (kind === "helped") return <circle className="mark-helped" r={size} />;
  if (kind === "hindered") {
    return <path className="mark-hindered" d={`M0 ${-wide}L${wide} 0L0 ${wide}L${-wide} 0Z`} />;
  }
  if (kind === "both") {
    return (
      <>
        <path className="mark-helped" d={`M-.5 ${-size}A${size} ${size} 0 0 0-.5 ${size}Z`} />
        <path className="mark-hindered" d={`M.5 ${-wide}L${wide} 0L.5 ${wide}Z`} />
      </>
    );
  }
  return <circle className="mark-open" r={size * 0.72} />;
}

// The same mark in a line of text. With a label where no words beside it say what it is
export function Mark({ kind, label }: { kind: Kind; label?: string }) {
  return (
    <svg
      className="mark"
      viewBox="-8 -8 16 16"
      role={label && "img"}
      aria-label={label}
      aria-hidden={!label}
    >
      <MarkShape kind={kind} size={5} />
    </svg>
  );
}
