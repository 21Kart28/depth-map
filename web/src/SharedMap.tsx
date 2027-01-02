import type { TherapistMap } from "./api";
import { Board } from "./Board";

// the part of one person's Map that a share holds, as the therapist gets it and as the person
// can look at it beforehand
export function SharedMap({ shared }: { shared: TherapistMap }) {
  return (
    <>
      <h3>Shared themes</h3>
      <ul className="tags">
        {shared.themes.map((theme) => (
          <li key={theme.id}>{theme.label}</li>
        ))}
      </ul>
      {shared.map.moments.length > 0 ? (
        <Board map={shared.map} readOnly />
      ) : (
        <p className="hint">
          No answer is shared yet. An answer is shared only when every theme on it is one of these.
        </p>
      )}
    </>
  );
}
