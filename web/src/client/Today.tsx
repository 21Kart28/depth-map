import { useEffect, useRef } from "react";
import { type Entry, isSafeResponse } from "../api";
import { IN_DANGER_SHORT } from "../crisis";
import { day } from "../kinds";
import { Linked } from "../Linked";
import { CrisisLines, SafeReply } from "../SafeReply";
import { NoTherapist } from "../NoTherapist";
import { MAX_LETTERS } from "../shell/useJournal";
import { ReadFirst, TalkButton, TalkTrace } from "../voice";
import { Waiting } from "../Waiting";
import { ForSession } from "./ForSession";
import type { Client } from "./useClient";
import { WhoReads } from "./WhoReads";

type Props = {
  client: Client;
  // in the demo: to the therapist's page, with this answer marked on it
  onSee?: (entryId: string) => void;
};

// one question, and under it what the two agreed and what the client wants to talk about
export function Today({ client, onSee }: Props) {
  const { mine, share, talk, sent, line, busy, answer, error, help } = client;
  const therapist = share?.therapist;
  const asked = useRef<HTMLHeadingElement>(null);
  const result = useRef<HTMLElement>(null);
  const goesOn = useRef(false);
  const isTalking = talk.state === "listening" || talk.state === "finishing";
  // a line for the session that the danger check stopped. Nothing beside the fixed reply asks for more
  const heldBack = line?.safe_response;
  const question = sent || heldBack ? null : mine?.question;

  const isDecided =
    sent && !isSafeResponse(sent.reply) && (!share || sent.isKept || share.shown.includes(sent.reply.id));

  // no other screen shows that the microphone is on. What was said so far still becomes text
  useEffect(() => () => talk.stop(), []);

  // the button that was used is gone once the answer is saved, or the line is stopped
  const isBack = useRef(sent !== null || heldBack != null);
  useEffect(() => {
    if (!isBack.current) {
      result.current?.focus({ preventScroll: true });
      if (result.current) window.scrollTo(0, 0);
    }
    isBack.current = false;
  }, [sent?.reply, heldBack]);

  useEffect(() => {
    if (!question || !goesOn.current) return;
    goesOn.current = false;
    asked.current?.focus({ preventScroll: true });
  }, [question]);

  let placeholder = talk.supported ? "Type, or press the microphone and talk." : "Type your answer here.";
  if (onSee) placeholder = `Type${talk.supported ? ", or press the microphone" : " here"}. Demo: nothing real, please.`;
  if (isTalking) placeholder = "Press Done to see your words.";

  // the demo's people go on answering
  if (!share && !onSee) return <NoTherapist sharing={mine?.sharing} />;

  function goOn(step: () => unknown) {
    goesOn.current = true;
    step();
    window.scrollTo(0, 0);
  }

  return (
    <div className="today client-today">
      {share?.next_session_on && !sent && (
        <p className="framing">
          Next session with {therapist}: {day(share.next_session_on)}
        </p>
      )}
      {sent && (
        <section ref={result} tabIndex={-1} aria-label="Your answer" className="saved">
          {isSafeResponse(sent.reply) ? (
            <SafeReply
              reply={sent.reply}
              note={
                therapist &&
                `${therapist} does not get this answer and is not told about it. If you want them to know, tell them yourself.`
              }
              isTalking={talk.state !== "off"}
            />
          ) : (
            <Saved client={client} entry={sent.reply} onSee={onSee} />
          )}
          <div className="actions">
            <button
              type="button"
              className={isDecided ? "outlined" : "quiet"}
              disabled={busy !== null}
              onClick={() => goOn(client.next)}
            >
              Next question
            </button>
          </div>
        </section>
      )}
      {heldBack && !sent && (
        <section ref={result} tabIndex={-1} aria-label="Your line" className="saved">
          <SafeReply
            reply={heldBack}
            note={`${therapist} did not get this line. ${
              line.hadOne ? "Your earlier line is off their page too. " : ""
            }If you want them to know, tell them yourself.`}
            isTalking={talk.state !== "off"}
          />
          <div className="actions">
            <button type="button" className="quiet" onClick={() => goOn(client.dropLine)}>
              Back to the question
            </button>
          </div>
        </section>
      )}
      {question && (
        <form
          className="question"
          onSubmit={(event) => {
            event.preventDefault();
            client.send();
          }}
        >
          <h2 ref={asked} tabIndex={-1}>
            <label htmlFor="answer">{question.text}</label>
          </h2>
          <div className="box">
            <div className="line">
              <TalkTrace talk={talk} />
            </div>
            <textarea
              id="answer"
              rows={4}
              maxLength={MAX_LETTERS}
              placeholder={placeholder}
              value={answer}
              readOnly={busy === "answer"}
              onChange={(event) => client.setAnswer(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && !isTalking) client.send();
              }}
            />
            {answer.length >= MAX_LETTERS && (
              <p role="status" className="hint">
                The box holds 5,000 characters. Anything after that was left out.
              </p>
            )}
            {client.isSpoken && !isTalking && answer.trim() && <ReadFirst />}
            <div className="actions">
              {!isTalking && (
                <button type="submit" className="main" disabled={busy !== null || !answer.trim()}>
                  {busy === "answer" ? "Saving..." : "Save"}
                </button>
              )}
              <TalkButton talk={talk} disabled={busy !== null} />
              {!answer.trim() && talk.state === "off" && (
                <button type="button" className="quiet" disabled={busy !== null} onClick={() => goOn(client.skip)}>
                  Skip
                </button>
              )}
            </div>
          </div>
        </form>
      )}
      {(busy === "answer" || busy === "question" || (!question && !sent && !heldBack)) && (
        <div role="status" className="waiting">
          <Waiting key={String(busy)} what={busy === "answer" ? "answer" : "question"} awake={!onSee} />
        </div>
      )}
      {error && (
        <div role="alert" className="failed">
          <p className="error">{error}</p>
          {help && <CrisisLines help={help} />}
        </div>
      )}
      {question && (
        <p className="crisis-line">
          {therapist && `${therapist} is not told when you write. `}
          <Linked text={IN_DANGER_SHORT} />
        </p>
      )}
      {share && !heldBack && !(sent && isSafeResponse(sent.reply)) && <ForSession client={client} share={share} />}
    </div>
  );
}

// The client's own words, how they were sorted, and who gets them. Nobody else can read the answer
// before the client has said so
function Saved({ client, entry, onSee }: Props & { entry: Entry }) {
  // the list has it with the changes the client made since
  const listed = client.mine!.entries.find(({ id }) => id === entry.id);
  return (
    <>
      <h2>Saved.</h2>
      {listed && (
        <>
          <p className="note">{listed.question_text}</p>
          <blockquote>{listed.response}</blockquote>
          <WhoReads client={client} entry={listed} isNew onSee={onSee && (() => onSee(entry.id))} />
        </>
      )}
    </>
  );
}
