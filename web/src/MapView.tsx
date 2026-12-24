import type { MapResponse, MapTheme } from "./api";
import exampleMap from "./exampleMap.json";

function day(date: string | number): string {
  return new Date(date).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export function MapView({ map }: { map: MapResponse | null }) {
  const ownThemes = map?.themes ?? [];
  const isExample = ownThemes.length === 0;
  return (
    <section aria-label="Map" className="map">
      <div className="map-intro">
        <div>
          <h2>What keeps coming back</h2>
          <p>
            Answer one question about something specific. The reply names the themes it found, and
            the ones that keep coming back over a couple of weeks get a row here. Each dot is one
            answer.
          </p>
          <p className="emergency-line">
            In the US, call 911 if you are in danger right now, or call or text 988 at any hour.
          </p>
        </div>
        <a href="#question" className="jump">
          Answer a question
        </a>
      </div>
      <div className="sheet">
        {isExample && (
          <div className="example-label">
            <h3>Example with made-up answers</h3>
            <p>
              {map
                ? "Your own Map has nothing in it yet. A theme needs 3 answers over at least 14 days."
                : "Your own Map shows here once the server answers."}
            </p>
          </div>
        )}
        <Themes
          themes={isExample ? exampleMap.themes : ownThemes}
          noun={isExample ? "made-up answers" : "answers"}
        />
      </div>
    </section>
  );
}

function Themes({ themes, noun }: { themes: MapTheme[]; noun: string }) {
  const start = Math.min(...themes.map((theme) => Date.parse(theme.first_seen)));
  const end = Math.max(...themes.map((theme) => Date.parse(theme.last_seen)));

  // every row has the same first and last day, so dots above each other are close in time;
  // one answer on its own has no span to divide by
  function percent(date: string): number {
    return ((Date.parse(date) - start) / (end - start || 1)) * 100;
  }

  return (
    <>
      <div className="dates" aria-hidden="true">
        {[0, 25, 50, 75, 100].map((left) => (
          <span key={left} style={{ left: `${left}%` }}>
            {day(start + ((end - start) * left) / 100)}
          </span>
        ))}
      </div>
      <ul className="themes">
        {themes.map((theme) => (
          <li key={theme.id}>
            <strong>{theme.label}</strong>
            <div className="timeline" aria-hidden="true">
              <div
                className="stretch"
                style={{
                  left: `${percent(theme.first_seen)}%`,
                  right: `${100 - percent(theme.last_seen)}%`,
                }}
              />
              {theme.passages.map((passage) => (
                <span key={passage.entry_id} style={{ left: `${percent(passage.created_at)}%` }} />
              ))}
            </div>
            <details>
              <summary>
                {theme.count} {noun}, {day(theme.first_seen)} to {day(theme.last_seen)}
              </summary>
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
    </>
  );
}
