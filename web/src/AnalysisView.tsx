import type { Analysis } from "./api";

export function AnalysisView({ analysis }: { analysis: Analysis }) {
  const themes = analysis.themes.map((theme) => theme.replaceAll("-", " "));
  return (
    <section aria-label="Analysis" className="panel">
      <h2>Themes</h2>
      {themes.length ? (
        <ul className="tags">
          {themes.map((theme) => (
            <li key={theme}>{theme}</li>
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
      <h2>Reflection</h2>
      <p>{analysis.reflection}</p>
    </section>
  );
}
