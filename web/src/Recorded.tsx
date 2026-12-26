import { useState } from "react";
import { AnalysisView } from "./AnalysisView";

// case t-04 of eval/themes.json and what the model wrote to it in the run of 2026-12-25 21:43.
// Recorded.test.tsx compares every word with the saved files. The run kept no tone words
export const RECORDED = {
  question:
    "Think of a recent time you wanted something from someone close to you and did not ask. What was it, and what did you do instead?",
  answer:
    "I wanted to ask my manager if I could move to the design team. I was sure she'd think I was ungrateful, so I never brought it up in our one-on-one.",
  analysis: {
    themes: ["anticipating-rejection", "holding-back"],
    tone: { labels: [] },
    reflection:
      "You wanted to ask about the design team, but you were sure your manager would think you were ungrateful, so it stayed unsaid.",
    follow_up_question: "When did you first feel sure she would think you were ungrateful?",
  },
};

export function Recorded() {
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
          <h2>{RECORDED.question}</h2>
          <blockquote>{RECORDED.answer}</blockquote>
          <AnalysisView analysis={RECORDED.analysis} />
          <h2>The question it asked back</h2>
          <p>{RECORDED.analysis.follow_up_question}</p>
        </>
      )}
    </div>
  );
}
