import { type FormEvent, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { About } from "./About";
import { applyAction } from "./actions";
import { AnalysisView } from "./AnalysisView";
import {
  type Entry,
  type MapAction,
  type MapResponse,
  type Question,
  type SafeResponse,
  getMap,
  getNextQuestion,
  isSafeResponse,
  postEntry,
  postMapAction,
} from "./api";
import { FeedbackForm } from "./FeedbackForm";
import { MapView } from "./MapView";
import { Notice } from "./Notice";
import { SafeReply } from "./SafeReply";
import { ThemeButton } from "./ThemeButton";
import { Waiting } from "./Waiting";

// there is no login, so each browser keeps its own client id and sees only its own entries
function browserClientId(): string {
  let id = localStorage.getItem("depthmap-client-id");
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem("depthmap-client-id", id);
  }
  return id;
}

export function App() {
  const [clientId] = useState(browserClientId);
  const [question, setQuestion] = useState<Question | null>(null);
  const [answer, setAnswer] = useState("");
  const [reply, setReply] = useState<Entry | SafeResponse | null>(null);
  const [map, setMap] = useState<MapResponse | null>(null);
  const [mapError, setMapError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const askSection = useRef<HTMLElement>(null);
  // the Map without the changes that are still being saved
  const savedMap = useRef<MapResponse | null>(null);
  const saves = useRef<Promise<unknown>>(Promise.resolve());
  const unsaved = useRef(0);
  const reads = useRef(0);

  async function run(step: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await step();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setBusy(false);
    }
  }

  // a reply that a later one or a new click has overtaken would undo that click
  async function readMap() {
    const read = ++reads.current;
    const next = await getMap(clientId);
    if (read !== reads.current || unsaved.current > 0) return;
    savedMap.current = next;
    flushSync(() => setMap(next));
  }

  function nextQuestion() {
    return run(async () => {
      setReply(null);
      setQuestion(null);
      setAnswer("");
      setQuestion(await getNextQuestion(clientId));
      await readMap();
    });
  }

  useEffect(() => {
    nextQuestion();
  }, []);

  // the button that was clicked is gone once the reply shows, so the focus moves to the reply
  useEffect(() => {
    if (reply) {
      askSection.current?.focus();
      askSection.current?.scrollIntoView();
    }
  }, [reply]);

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!question) return;
    run(async () => {
      setReply(await postEntry(clientId, question.id, answer));
      await readMap();
      // after a first answer the example above gives way to a much shorter Map
      askSection.current?.scrollIntoView();
    });
  }

  // the Map changes right away and the server is told after, one change at a time, because the
  // order they arrive in is the order that counts
  async function act(action: MapAction) {
    setMapError(null);
    setMap((now) => now && applyAction(now, action));
    unsaved.current++;
    const save = saves.current.then(() => postMapAction(clientId, action));
    saves.current = save.catch(() => {});
    try {
      await save;
      savedMap.current = savedMap.current && applyAction(savedMap.current, action);
    } catch (failure) {
      setMapError(`That change was not saved. ${(failure as Error).message}`);
    }
    if (--unsaved.current > 0) return;
    setMap(savedMap.current);
    readMap().catch(() => {});
  }

  const nextButton = (
    <button
      type="button"
      onClick={() => {
        nextQuestion();
        askSection.current?.focus();
      }}
      disabled={busy}
    >
      Next question
    </button>
  );

  return (
    <main>
      <header>
        <h1>Depth Map</h1>
        <ThemeButton />
      </header>
      <MapView map={map} error={mapError} onAction={act} />
      <section
        id="question"
        aria-label="Question and reply"
        className="ask"
        ref={askSection}
        tabIndex={-1}
      >
        <div>
          {question && !reply && (
            <form onSubmit={submit}>
              {question.framing && <p>{question.framing}</p>}
              <label htmlFor="answer">{question.text}</label>
              <textarea
                id="answer"
                rows={5}
                maxLength={5000}
                value={answer}
                onChange={(event) => setAnswer(event.target.value)}
              />
              <button type="submit" disabled={busy || !answer.trim()}>
                Send
              </button>
            </form>
          )}
          {question && reply && !isSafeResponse(reply) && (
            <>
              <AnalysisView analysis={reply.analysis} />
              <p className="saved">
                Your answer is saved and its themes are on your Map. A theme gets a solid line once it
                has come up in at least 3 answers over at least 14 days.
              </p>
              {nextButton}
              <div className="answered">
                <h2>{question.text}</h2>
                <blockquote>{answer}</blockquote>
              </div>
            </>
          )}
          {reply && isSafeResponse(reply) && (
            <>
              <SafeReply reply={reply} />
              {nextButton}
            </>
          )}
          {busy && <Waiting />}
          {error && <p role="alert">{error}</p>}
          {error && !question && (
            <button type="button" onClick={nextQuestion}>
              Try again
            </button>
          )}
        </div>
        <Notice />
      </section>
      <footer>
        <FeedbackForm clientId={clientId} />
        <About />
        <a href="https://github.com/21Kart28/depth-map">Code on GitHub</a>
      </footer>
    </main>
  );
}
