import { type FormEvent, useEffect, useState } from "react";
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
import { SafeReply } from "./SafeReply";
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

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!question) return;
    run(async () => {
      setReply(await postEntry(clientId, question.id, answer));
      setMap(await getMap(clientId));
    });
  }

  return (
    <main>
      <About />
      {question && !reply && (
        <form onSubmit={submit}>
          {question.framing && <p className="framing">{question.framing}</p>}
          <label htmlFor="answer">{question.text}</label>
          <textarea
            id="answer"
            rows={6}
            maxLength={5000}
            value={answer}
            onChange={(event) => setAnswer(event.target.value)}
          />
          <button type="submit" disabled={busy || !answer.trim()}>
            Send
          </button>
        </form>
      )}
      {reply && (isSafeResponse(reply) ? <SafeReply reply={reply} /> : <AnalysisView analysis={reply.analysis} />)}
      {reply && (
        <button type="button" onClick={nextQuestion} disabled={busy}>
          Next question
        </button>
      )}
      {busy && <Waiting />}
      {error && <p role="alert">{error}</p>}
      {error && !question && (
        <button type="button" onClick={nextQuestion}>
          Try again
        </button>
      )}
      {map && <MapView map={map} />}
      <footer>
        <FeedbackForm clientId={clientId} />
        <a href="https://github.com/21Kart28/depth-map">Code on GitHub</a>
      </footer>
    </main>
  );
}
