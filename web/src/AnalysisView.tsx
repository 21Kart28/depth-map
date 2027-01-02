import type { ReactNode } from "react";
import type { Analysis } from "./api";
import labels from "./labels.json";
import { ReadAloud } from "./voice";

// the names the Map uses; scripts/make_sample_map.py writes them from the codebook
export const nameOf = (theme: string) => (labels as Record<string, string>)[theme] ?? theme;

// children: what stands in place of the list of themes
// isTalking: the microphone is on and would hear the page read
type Props = { analysis: Analysis; isTalking?: boolean; children?: ReactNode };

export function AnalysisView({ analysis, isTalking, children }: Props) {
  const { reflection, themes, tone } = analysis;
  return (
    <section aria-label="Reply" className="reply">
      {reflection && (
        <>
          <div className="reply-head">
            <h2>Reply</h2>
            <ReadAloud text={reflection} disabled={isTalking} />
          </div>
          <p>{reflection}</p>
        </>
      )}
      {children ?? (
        <p className="note">
          {themes.length > 0 ? `Themes: ${themes.map(nameOf).join(", ")}` : "No theme was found in it."}
        </p>
      )}
      {tone && tone.labels.length > 0 && <p className="note">Tone: {tone.labels.join(", ")}</p>}
    </section>
  );
}
