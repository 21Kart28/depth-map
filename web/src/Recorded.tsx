import { useState } from "react";
import { AnalysisView } from "./AnalysisView";

// case t-05 of eval/themes.json and what the model wrote to it in the run of 2026-12-25 21:43.
// Recorded.test.tsx compares every word with the saved files. The run kept no tone words
export const RECORDED = {
  answer:
    "My brother called at eleven asking me to help with his cover letter. I stayed up with him until two even though I had an early shift, and I was wrecked the whole next day.",
  analysis: {
    themes: ["caretaking-at-cost"],
    tone: { labels: [] },
    reflection:
      "You stayed up with him until two on his cover letter, even with an early shift, and the next day you were wrecked.",
    follow_up_question: "What was going through your mind when he called at eleven?",
  },
};

export function Recorded({ question }: { question: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="recorded">
      <button type="button" className="text" aria-expanded={open} onClick={() => setOpen(!open)}>
        See a recorded reply from an AI model
      </button>
      {open && (
        <>
          <p className="hint">
            Recorded on December 25, 2026. The answer is made up. The reply is what the AI model
            Claude Haiku 5.5 wrote to it in a test run, word for word.
          </p>
          <h2>{question}</h2>
          <blockquote>{RECORDED.answer}</blockquote>
          <AnalysisView analysis={RECORDED.analysis} />
          <h2>The question it asked back</h2>
          <p>{RECORDED.analysis.follow_up_question}</p>
        </>
      )}
    </div>
  );
}
