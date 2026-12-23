import type { MapResponse } from "./api";

export function MapView({ map }: { map: MapResponse }) {
  return (
    <section aria-label="Map">
      <h2>Map</h2>
      {map.themes.length === 0 ? (
        <p>
          Nothing here yet. A theme shows up once it has come up in at least 3 of your answers,
          with at least 14 days between the first and the last.
        </p>
      ) : (
        <ul>
          {map.themes.map((theme) => (
            <li key={theme.id}>
              <strong>{theme.label}</strong>: {theme.count} entries,{" "}
              {theme.first_seen.slice(0, 10)} to {theme.last_seen.slice(0, 10)}
              <ul>
                {theme.passages.map((passage) => (
                  <li key={passage.entry_id}>{passage.text}</li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
