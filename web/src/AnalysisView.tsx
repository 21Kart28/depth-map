import type { Analysis } from "./api";
import labels from "./labels.json";

// the names the Map uses; scripts/make_sample_map.py writes them from the codebook
export const nameOf = (theme: string) => (labels as Record<string, string>)[theme] ?? theme;

export function AnalysisView({ analysis }: { analysis: Analysis }) {
  return (
    <section aria-label="Analysis" className="panel">
      <h2>Reflection</h2>
      <p>{analysis.reflection}</p>
      <h2>Themes</h2>
      {analysis.themes.length ? (
        <ul className="tags">
          {analysis.themes.map((theme) => (
            <li key={theme}>{nameOf(theme)}</li>
          ))}
        </ul>
      ) : (
        <p>none</p>
      )}
      {analysis.tone.labels.length > 0 && (
        <>
          <h2>Tone</h2>
          <p>{analysis.tone.labels.join(", ")}</p>
        </>
      )}
    </section>
  );
}
