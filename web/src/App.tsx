import { type FormEvent, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { About } from "./About";
import { Account, AccountForm } from "./Account";
import { applyAction } from "./actions";
import { AnalysisView } from "./AnalysisView";
import {
  ApiError,
  type CrisisHelp,
  type Entry,
  type MapAction,
  type MapResponse,
  type Me,
  type Question,
  type Readers,
  type SafeResponse,
  getHealth,
  getMap,
  getMe,
  getNextQuestion,
  isSafeResponse,
  isUnknownToken,
  newGuest,
  postEntry,
  postMapAction,
} from "./api";
import { FeedbackForm } from "./FeedbackForm";
import { MapView } from "./MapView";
import { IN_DANGER, Notice } from "./Notice";
import { CrisisLines, SafeReply } from "./SafeReply";
import { dropToken, saveSession, savedSession } from "./session";
import { ThemeButton } from "./ThemeButton";
import { Waiting } from "./Waiting";
import { YourData } from "./YourData";

const EMPTY_MAP: MapResponse = { themes: [], emerging: [], branches: [], moments: [], links: [] };

export function App() {
  // undefined until the server has said who this is, null for someone it stores nothing about
  const [me, setMe] = useState<Me | null>();
  // what reads a guest's answers, for the page to say so before there is a guest
  const [forGuests, setForGuests] = useState<Readers>();
  // the name of an account whose token the server no longer takes
  const [signedOut, setSignedOut] = useState<string | null>(null);
  const [question, setQuestion] = useState<Question | null>(null);
  const [answer, setAnswer] = useState("");
  const [reply, setReply] = useState<Entry | SafeResponse | null>(null);
  const [map, setMap] = useState<MapResponse | null>(null);
  const [mapError, setMapError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [help, setHelp] = useState<CrisisHelp | null>(null);
  const [busy, setBusy] = useState(false);
  const askSection = useRef<HTMLElement>(null);
  const failed = useRef<HTMLDivElement>(null);
  // the Map without the changes that are still being saved
  const savedMap = useRef<MapResponse | null>(null);
  const saves = useRef<Promise<unknown>>(Promise.resolve());
  const unsaved = useRef(0);
  const reads = useRef(0);

  async function run(step: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setHelp(null);
    try {
      await step();
    } catch (failure) {
      showHelp(failure);
      setError(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setBusy(false);
    }
  }

  // help from an earlier try stays when the next one fails without any
  function showHelp(failure: unknown) {
    if (failure instanceof ApiError && failure.help) setHelp(failure.help);
  }

  async function refresh() {
    const read = ++reads.current;
    let who: Me | null = null;
    let next = EMPTY_MAP;
    if (savedSession()?.token) {
      try {
        [who, next] = await Promise.all([getMe(), getMap()]);
      } catch (failure) {
        if (!isUnknownToken(failure)) throw failure;
        dropToken();
      }
    }
    // a reply that a later one or a new click has overtaken would undo that click
    if (read !== reads.current || unsaved.current > 0) return;
    savedMap.current = next;
    flushSync(() => {
      setMe(who);
      setMap(next);
      setSignedOut(who ? null : (savedSession()?.username ?? null));
    });
  }

  function nextQuestion() {
    return run(async () => {
      setReply(null);
      setQuestion(null);
      setAnswer("");
      setQuestion(await getNextQuestion());
      await refresh();
    });
  }

  // nothing of the person before stays on the page
  function startOver() {
    setMap(EMPTY_MAP);
    return nextQuestion();
  }

  function signedIn() {
    setSignedOut(null);
    if (reply || !answer.trim()) return startOver();
    setMap(EMPTY_MAP);
    return run(refresh);
  }

  useEffect(() => {
    // older versions of the page kept an id here that opened someone's answers
    localStorage.removeItem("depthmap-client-id");
    nextQuestion();
    // a server that is down already shows as an error where the question would be
    getHealth().then(setForGuests, () => {});
  }, []);

  // the button that was clicked is gone once the reply shows, so the focus moves to the reply
  useEffect(() => {
    if (reply) {
      askSection.current?.focus();
      askSection.current?.scrollIntoView();
    }
  }, [reply]);

  useEffect(() => {
    failed.current?.scrollIntoView({ block: "nearest" });
  }, [error, help]);

  async function sendAnswer(questionId: string) {
    // when no guest can be made the answer goes out anyway: it cannot be saved, but the server
    // still looks at it for danger and answers with the crisis lines
    if (!savedSession()) await newGuest().catch(() => {});
    try {
      return await postEntry(questionId, answer);
    } catch (failure) {
      if (!isUnknownToken(failure)) throw failure;
      showHelp(failure);
      dropToken();
      const name = savedSession()?.username;
      if (name) {
        setSignedOut(name);
        throw new Error("You are signed out, so your answer was not sent. It is still in the box.");
      }
      // a guest cannot get the old token back, so the answer goes to a new one
      await newGuest();
      return postEntry(questionId, answer);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!question) return;
    run(async () => {
      setReply(await sendAnswer(question.id));
      await refresh();
      // after a first answer the example above gives way to a much shorter Map
      askSection.current?.scrollIntoView();
    });
  }

  function goOnAsGuest() {
    saveSession(null);
    setSignedOut(null);
    setError(null);
    askSection.current?.focus();
  }

  // the Map changes right away and the server is told after, one change at a time, because the
  // order they arrive in is the order that counts
  async function act(action: MapAction) {
    setMapError(null);
    setMap((now) => now && applyAction(now, action));
    unsaved.current++;
    const save = saves.current.then(() => postMapAction(action));
    saves.current = save.catch(() => {});
    try {
      await save;
      savedMap.current = savedMap.current && applyAction(savedMap.current, action);
    } catch (failure) {
      setMapError(`That change was not saved. ${(failure as Error).message}`);
    }
    if (--unsaved.current > 0) return;
    setMap(savedMap.current);
    refresh().catch(() => {});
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
          {signedOut && (
            <section aria-label="Sign in again" className="panel sign-in">
              <h2>Your sign-in has ended</h2>
              <p>It lasts 30 days. Sign in again to see your Map and to send answers.</p>
              <AccountForm name={signedOut} onDone={signedIn} />
              <button type="button" className="text" onClick={goOnAsGuest}>
                Go on without the account
              </button>
            </section>
          )}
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
                {reply.analysis.themes.length > 0
                  ? "Your answer is saved and its themes are on your Map. A theme gets a solid line once it has come up in at least 3 answers over at least 14 days."
                  : "Your answer is saved. No theme was found in it, so your Map stays as it was."}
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
          {(error || (help && !reply)) && (
            // one block, so a screen reader says all of it and a small phone scrolls to all of it
            <div ref={failed} role="alert">
              {error && <p className="error">{error}</p>}
              {help && !reply ? (
                <section aria-label="Help right now" className="panel">
                  <CrisisLines help={help} />
                </section>
              ) : (
                <p>{IN_DANGER}</p>
              )}
            </div>
          )}
          {error && !question && (
            <button type="button" onClick={nextQuestion}>
              Try again
            </button>
          )}
        </div>
        <Notice readers={me ?? forGuests} />
      </section>
      <footer>
        {me !== undefined && !signedOut && (
          // an answer on its way would be stored again under a new guest after a delete
          <fieldset disabled={busy} className="plain">
            <YourData me={me} onDeleted={startOver} onLost={() => run(refresh)} />
            <Account
              me={me}
              onCodeTried={() => run(refresh)}
              onMade={() => run(refresh)}
              onSignedIn={signedIn}
              onSignedOut={startOver}
            />
          </fieldset>
        )}
        <FeedbackForm />
        <About readers={me ?? forGuests} />
        <a href="https://github.com/21Kart28/depth-map">Code on GitHub</a>
      </footer>
    </main>
  );
}
