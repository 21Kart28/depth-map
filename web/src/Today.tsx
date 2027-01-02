import { useEffect, useRef, useState } from "react";
import { AnalysisView, nameOf } from "./AnalysisView";
import { type Entry, type MapResponse, isSafeResponse } from "./api";
import { answers } from "./kinds";
import { CrisisLine, Notice } from "./Notice";
import { Recorded } from "./Recorded";
import { CrisisLines, SafeReply } from "./SafeReply";
import { short } from "./short";
import { FIRST, type Journal, MAX_LETTERS } from "./shell/useJournal";
import { ReadFirst, TalkButton, TalkTrace } from "./voice";
import { Waiting } from "./Waiting";

// fits FIRST, for a visitor who does not want to think of one
const MADE_UP =
  "I wanted my sister to ask how my first week at work went. She talked about her move for the whole call. I said I had to go, and I did not bring it up when she texted later.";
// the reply should still be on the screen under a long answer
const LONG = 400;

type Props = { journal: Journal; onNewAccount: () => void };

export function Today({ journal, onNewAccount }: Props) {
  const { question, answer, reply, answered, busy, error, help, box, seen, talk, send } = journal;
  const section = useRef<HTMLElement>(null);
  const safeReply = useRef<HTMLElement>(null);
  const asked = useRef<HTMLHeadingElement>(null);
  const failed = useRef<HTMLDivElement>(null);
  const goesOn = useRef(false);
  const isSafe = reply !== null && isSafeResponse(reply);
  const isNewGuest = !reply && !journal.name && !journal.me?.answers;
  // no Send until the last words are in the box
  const isTalking = talk.state === "listening" || talk.state === "finishing";
  let placeholder = talk.supported ? "Type, or press the microphone and talk." : "Type your answer here.";
  if (isTalking) placeholder = "Press Done to see your words.";

  // no other screen shows that the microphone is on. What was said so far still becomes text
  useEffect(() => () => talk.stop(), []);

  // the button that was clicked is gone once the reply shows, so the focus moves to the reply
  useEffect(() => {
    if (!reply || seen.current === reply) return;
    seen.current = reply;
    // with the focus on the fixed reply alone, a screen reader reads it out
    const part = safeReply.current ?? section.current;
    part?.focus({ preventScroll: true });
    section.current?.scrollIntoView();
  }, [reply]);

  useEffect(() => {
    if (!question || !goesOn.current) return;
    goesOn.current = false;
    asked.current?.focus({ preventScroll: true });
  }, [question]);

  useEffect(() => {
    failed.current?.scrollIntoView({ block: "nearest" });
  }, [error, help]);

  // the button goes with its question, and the focus waits here for the next one
  function goTo(step: () => unknown) {
    if (step() === false) return;
    goesOn.current = true;
    section.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }

  return (
    <section aria-label="Question and reply" className="today" ref={section} tabIndex={-1}>
      {answered && (
        <div className="sent">
          <p className="note">{answered.question}</p>
          <Sent text={answered.answer} />
        </div>
      )}
      {reply && isSafeResponse(reply) && <SafeReply reply={reply} isTalking={talk.state !== "off"} ref={safeReply} />}
      {reply && !isSafeResponse(reply) && (
        <AnalysisView analysis={reply.analysis} isTalking={talk.state !== "off"}>
          <Added entry={reply} map={journal.map} />
        </AnalysisView>
      )}
      {answered?.first && !journal.name && (
        <p className="note">
          <button type="button" className="text" disabled={journal.noAccount} onClick={onNewAccount}>
            Make an account
          </button>{" "}
          to keep your Map and open it in another browser.
        </p>
      )}
      {question && (
        <form
          className="question"
          onSubmit={(event) => {
            event.preventDefault();
            send();
          }}
        >
          <p className="framing">
            {isNewGuest && "This is an early version that no clinician has checked. "}
            {question.framing}
          </p>
          <h2 ref={asked} tabIndex={-1}>
            <label htmlFor="answer">{question.text}</label>
          </h2>
          <div className="box">
            <div className="line">
              <TalkTrace talk={talk} />
            </div>
            <textarea
              id="answer"
              ref={box}
              rows={4}
              maxLength={MAX_LETTERS}
              placeholder={placeholder}
              value={answer}
              // what is typed while an answer is on its way would go with it when the reply comes
              readOnly={busy === "answer"}
              onChange={(event) => journal.setAnswer(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && !isTalking) send();
              }}
            />
            {answer.length >= MAX_LETTERS && (
              <p role="status" className="hint">
                The box holds 5,000 characters. Anything after that was left out.
              </p>
            )}
            {journal.isSpoken && !isTalking && answer.trim() && <ReadFirst />}
            <div className="actions">
              <TalkButton talk={talk} disabled={busy !== null} />
              {!isTalking && (
                <button type="submit" className="main" disabled={busy !== null}>
                  {busy === "answer" ? "Sending..." : "Send"}
                </button>
              )}
              {!reply && !answer.trim() && talk.state === "off" && (
                <button
                  type="button"
                  className="quiet"
                  disabled={busy !== null}
                  onClick={() => goTo(journal.skip)}
                >
                  Skip
                </button>
              )}
              {!reply && question.text === FIRST.text && !answer.trim() && talk.state === "off" && (
                <button
                  type="button"
                  className="quiet"
                  onClick={() => {
                    journal.setAnswer(MADE_UP);
                    box.current?.focus();
                  }}
                >
                  Use an example
                </button>
              )}
              {reply && (
                <button
                  type="button"
                  className="quiet"
                  disabled={busy !== null || isTalking}
                  onClick={() => goTo(journal.goOn)}
                >
                  Next question
                </button>
              )}
            </div>
          </div>
        </form>
      )}
      {reply && !question && (
        <div className="actions">
          <button
            type="button"
            // after the fixed reply the numbers in it are what stands out
            className={isSafe ? "text" : "main"}
            disabled={busy !== null}
            onClick={() => goTo(journal.goOn)}
          >
            Next question
          </button>
        </div>
      )}
      {/* always on the page: it keeps its height, and a screen reader reads what appears in it */}
      <div role="status" className="waiting">
        {journal.waiting && (
          <Waiting key={journal.waiting} what={journal.waiting} awake={journal.awake} />
        )}
      </div>
      {error || help ? (
        // one block, so a screen reader says all of it and a small phone scrolls to all of it
        <div ref={failed} role="alert" className="failed">
          {error && <p className="error">{error}</p>}
          {help ? (
            <section aria-label="Help right now">
              <CrisisLines help={help} />
            </section>
          ) : (
            <CrisisLine />
          )}
        </div>
      ) : (
        !isSafe && <CrisisLine />
      )}
      {journal.canRetry && (
        <button type="button" className="outlined" onClick={() => goTo(journal.retry)}>
          Try again
        </button>
      )}
      <Notice readers={journal.readers} />
      {reply && !isSafeResponse(reply) && reply.provider === "fake" && <Recorded />}
    </section>
  );
}

function Sent({ text }: { text: string }) {
  const [whole, setWhole] = useState(false);
  return (
    <>
      <blockquote>{whole ? text : short(text, LONG)}</blockquote>
      {text.length > LONG && (
        <button type="button" className="text" aria-expanded={whole} onClick={() => setWhole(!whole)}>
          {whole ? "Show less" : "Show all of it"}
        </button>
      )}
    </>
  );
}

// what this answer changed on the Map. The counts come with the Map, which is read after the reply
function Added({ entry, map }: { entry: Entry; map: MapResponse | null }) {
  const { themes } = entry.analysis;
  if (themes.length === 0) return <p className="note">Saved. Nothing new for your Map this time.</p>;
  const onMap = [...(map?.themes ?? []), ...(map?.emerging ?? [])];
  const parts = themes.map((id) => {
    const theme = onMap.find((other) => other.id === id);
    const count = theme?.entry_ids.includes(entry.id) ? theme.entry_ids.length : 0;
    const times = count === 1 ? " (first time)" : ` (${answers(count)})`;
    return (theme?.label ?? nameOf(id)) + (count ? times : "");
  });
  return (
    <p>
      <a href="#map">Added to your Map: {parts.join(", ")}</a>
    </p>
  );
}
