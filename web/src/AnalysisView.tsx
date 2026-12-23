import type { Analysis } from "./api";

export function AnalysisView({ analysis }: { analysis: Analysis }) {
  const themes = analysis.themes.map((theme) => theme.replaceAll("-", " "));
  return (
    <section aria-label="Analysis">
      <p>{analysis.reflection}</p>
      <p className="follow-up">{analysis.follow_up_question}</p>
      <dl>
        <dt>Themes</dt>
        <dd>{themes.length ? themes.join(", ") : "none"}</dd>
        <dt>Tone</dt>
        <dd>{analysis.tone.labels.join(", ")}</dd>
      </dl>
    </section>
  );
}
