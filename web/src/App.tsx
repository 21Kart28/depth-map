import { type FormEvent, useEffect, useRef, useState } from "react";
import { About } from "./About";
import { AnalysisView } from "./AnalysisView";
import {
  type Entry,
  type MapResponse,
  type Question,
  type SafeResponse,
  getMap,
  getNextQuestion,
  isSafeResponse,
  postEntry,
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
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const askSection = useRef<HTMLElement>(null);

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

  function nextQuestion() {
    return run(async () => {
      setReply(null);
      setQuestion(null);
      setAnswer("");
      setQuestion(await getNextQuestion(clientId));
      setMap(await getMap(clientId));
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
      setMap(await getMap(clientId));
    });
  }

  const nextButton = (
    <button type="button" onClick={nextQuestion} disabled={busy}>
      Next question
    </button>
  );

  return (
    <main>
      <header>
        <h1>Depth Map</h1>
        <ThemeButton />
      </header>
      <MapView map={map} />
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
                Your answer is saved. A theme gets a row on your Map once it has come up in at least
                3 answers over at least 14 days.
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
