import type { MapResponse, MapTheme } from "./api";
import exampleMap from "./exampleMap.json";

function day(date: string): string {
  return new Date(date).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export function MapView({ map }: { map: MapResponse | null }) {
  const hasThemes = map !== null && map.themes.length > 0;
  return (
    <section aria-label="Map" className="map">
      <h2>Map</h2>
      {hasThemes ? (
        <Themes themes={map.themes} />
      ) : (
        <>
          <p>
            {map && "Nothing here yet. "}A theme shows up once it has come up in at least 3 of your
            answers, with at least 14 days between the first and the last.
          </p>
          <h3>Example with made-up answers</h3>
          <Themes themes={exampleMap.themes} />
        </>
      )}
    </section>
  );
}

function Themes({ themes }: { themes: MapTheme[] }) {
  const start = Math.min(...themes.map((theme) => Date.parse(theme.first_seen)));
  const end = Math.max(...themes.map((theme) => Date.parse(theme.last_seen)));

  // every row has the same first and last day, so dots above each other are close in time;
  // one answer on its own has no span to divide by
  function position(date: string): string {
    return `${((Date.parse(date) - start) / (end - start || 1)) * 100}%`;
  }

  return (
    <ul className="themes">
      {themes.map((theme) => (
        <li key={theme.id}>
          <div className="theme-name">
            <strong>{theme.label}</strong>
            <span>
              {theme.count} answers, {day(theme.first_seen)} to {day(theme.last_seen)}
            </span>
          </div>
          <div className="timeline" aria-hidden="true">
            {theme.passages.map((passage) => (
              <span key={passage.entry_id} style={{ left: position(passage.created_at) }} />
            ))}
          </div>
          <details open={theme === themes[0]}>
            <summary>Read the {theme.count} answers</summary>
            <ol>
              {theme.passages.map((passage) => (
                <li key={passage.entry_id}>
                  <time dateTime={passage.created_at}>{day(passage.created_at)}</time>
                  <span>{passage.text}</span>
                </li>
              ))}
            </ol>
          </details>
        </li>
      ))}
    </ul>
  );
}
