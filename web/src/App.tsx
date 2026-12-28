import { type FormEvent, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { About } from "./About";
import { Account, AccountForm } from "./Account";
import { applyAction } from "./actions";
import { AnalysisView } from "./AnalysisView";
import {
  type AnswerTo,
  ApiError,
  type CrisisHelp,
  type Entry,
  type MapAction,
  type MapResponse,
  type Me,
  type Readers,
  type SafeResponse,
  TOO_LATE,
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
import { Linked } from "./Linked";
import { MapView } from "./MapView";
import { IN_DANGER, Notice } from "./Notice";
import { CrisisLines, SafeReply } from "./SafeReply";
import { Recorded } from "./Recorded";
import { dropToken, saveSession, savedSession } from "./session";
import { ThemeButton } from "./ThemeButton";
import { Waiting } from "./Waiting";
import { YourData } from "./YourData";

const EMPTY_MAP: MapResponse = { themes: [], emerging: [], branches: [], moments: [], links: [] };
// the server takes no more than this many in a row
const MAX_FOLLOW_UPS = 2;
const MAX_LETTERS = 5000;
// fits FIRST, for a visitor who does not want to think of one
const MADE_UP =
  "I wanted my sister to ask how my first week at work went. She talked about her move for the whole call. I said I had to go, and I did not bring it up when she texted later.";
// an answer can be sent before the server has said what reads it, so until then the page tells of
// the case where it goes to a company
const NOT_KNOWN_YET: Readers = { provider: "anthropic", risk_check: "anthropic" };
const LOSE_TEXT = "Go to the next question? What is in the box was not sent and will be lost.";

// the question the answer box is for. inARow counts the follow-ups up to this one
type Asked = { text: string; framing?: string; to: AnswerTo; inARow: number };

// what the bank asks a new visitor, so the page can ask it before the server is awake
export const FIRST: Asked = {
  framing: "Start with a single moment with another person.",
  text: "Think of one recent interaction that stuck with you. What did you want from the other person, how did they respond, and what did you do next?",
  to: { question_id: "rel-ep-01" },
  inARow: 0,
};

// the question at the end of a reply, if it can be answered. The keyword program ends every reply
// with the same one, whatever the answer was
function askedBack(reply: Entry | SafeResponse, inARow: number): Asked | null {
  if (isSafeResponse(reply) || reply.provider === "fake" || inARow === MAX_FOLLOW_UPS) return null;
  const text = reply.analysis.follow_up_question;
  return { text, to: { follow_up_to: reply.id }, inARow: inARow + 1 };
}

async function getBankQuestion(): Promise<Asked> {
  const { id, ...next } = await getNextQuestion();
  return { ...next, to: { question_id: id }, inARow: 0 };
}

export function App() {
  // undefined until the server has said who this is, null for someone it stores nothing about
  const [me, setMe] = useState<Me | null>();
  // what reads a guest's answers, for the page to say so before there is a guest
  const [forGuests, setForGuests] = useState<Readers>();
  // the name of an account whose token the server no longer takes
  const [signedOut, setSignedOut] = useState<string | null>(null);
  const [question, setQuestion] = useState<Asked | null>(FIRST);
  const [answer, setAnswer] = useState("");
  const [reply, setReply] = useState<Entry | SafeResponse | null>(null);
  // what the reply is about; a flagged answer is not shown again
  const [answered, setAnswered] = useState<{ question: string; answer: string } | null>(null);
  const [map, setMap] = useState<MapResponse | null>(null);
  const [mapError, setMapError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [help, setHelp] = useState<CrisisHelp | null>(null);
  // what the person waits for. The first load is apart from it, because it can last a minute and
  // an answer can be sent in that time
  const [busy, setBusy] = useState<"answer" | "question" | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const [deletes, setDeletes] = useState(0);
  const askSection = useRef<HTMLElement>(null);
  const safeReply = useRef<HTMLElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const failed = useRef<HTMLDivElement>(null);
  // the Map without the changes that are still being saved
  const savedMap = useRef<MapResponse | null>(null);
  const saves = useRef<Promise<unknown>>(Promise.resolve());
  const unsaved = useRef(0);
  const reads = useRef(0);
  // goes up with each answer sent and each next question, so that what was asked for before it
  // changes nothing when it comes in late
  const turns = useRef(0);

  async function run(what: "answer" | "question", step: () => Promise<void>) {
    turns.current++;
    setBusy(what);
    setError(null);
    setLoadFailed(false);
    setHelp(null);
    try {
      await step();
    } catch (failure) {
      showHelp(failure);
      setError((failure as Error).message);
      if (what === "answer") box.current?.focus({ preventScroll: true });
    } finally {
      setBusy(null);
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
    const token = savedSession()?.token;
    if (token) {
      try {
        [who, next] = await Promise.all([getMe(), getMap()]);
      } catch (failure) {
        if (!isUnknownToken(failure)) throw failure;
        dropToken(token);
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

  async function reload() {
    const turn = turns.current;
    try {
      await refresh();
    } catch (failure) {
      if (turn === turns.current) setError((failure as Error).message);
    }
  }

  async function load() {
    const turn = turns.current;
    setLoading(true);
    setError(null);
    setLoadFailed(false);
    getHealth().then(setForGuests, () => {});
    try {
      const next = await getBankQuestion();
      // someone who was here before gets another question than FIRST, unless they are already
      // typing an answer to it
      if (turn === turns.current && !box.current?.value.trim()) setQuestion(next);
      await refresh();
    } catch (failure) {
      if (turn === turns.current) {
        setError((failure as Error).message);
        setLoadFailed(true);
      }
    } finally {
      setLoading(false);
    }
  }

  function nextQuestion() {
    return run("question", async () => {
      setReply(null);
      setAnswered(null);
      setQuestion(null);
      setAnswer("");
      setQuestion(await getBankQuestion());
      reload();
    });
  }

  // nothing of the person before stays on the page, also when their Map is still on its way
  function startOver() {
    reads.current++;
    setMap(EMPTY_MAP);
    return nextQuestion();
  }

  function signedIn() {
    // a follow-up question stays open only for the account that was asked
    const sameName = signedOut !== null && savedSession()?.username === signedOut;
    setSignedOut(null);
    if ((reply && !sameName) || !answer.trim()) return startOver();
    setMap(EMPTY_MAP);
    setError(null);
    setHelp(null);
    return reload();
  }

  useEffect(() => {
    // older versions of the page kept an id here that opened someone's answers
    localStorage.removeItem("depthmap-client-id");
    load();
  }, []);

  // the button that was clicked is gone once the reply shows, so the focus moves to the reply
  useEffect(() => {
    if (!reply) return;
    // with the focus on the fixed reply alone, a screen reader reads it out
    const section = safeReply.current ?? askSection.current;
    section?.focus();
    section?.scrollIntoView();
  }, [reply]);

  useEffect(() => {
    failed.current?.scrollIntoView({ block: "nearest" });
  }, [error, help]);

  async function sendAnswer(to: AnswerTo) {
    const isFollowUp = "follow_up_to" in to;
    // when no guest can be made the answer goes out anyway: it cannot be saved, but the server
    // still looks at it for danger and answers with the crisis lines
    if (!savedSession() && !isFollowUp) await newGuest().catch(() => {});
    const token = savedSession()?.token;
    try {
      return await postEntry(to, answer);
    } catch (failure) {
      if (!isUnknownToken(failure)) throw failure;
      dropToken(token);
      const session = savedSession();
      if (session && !session.token) {
        showHelp(failure);
        setSignedOut(session.username);
        throw new Error("You are signed out, so your answer was not sent. It is still in the box.");
      }
      // the entry it follows went with the old token
      if (isFollowUp) {
        showHelp(failure);
        throw new Error(TOO_LATE);
      }
      // a guest cannot get the old token back, so the answer goes to a new one. The help that came
      // with this error shows only when that fails too
      try {
        if (!session) await newGuest();
        return await postEntry(to, answer);
      } catch (second) {
        showHelp(failure);
        throw second;
      }
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    // Ctrl+Enter gets here also when the button is disabled
    if (!question || busy || !answer.trim()) return;
    run("answer", async () => {
      const next = await sendAnswer(question.to);
      setReply(next);
      setAnswered(isSafeResponse(next) ? null : { question: question.text, answer });
      setQuestion(askedBack(next, question.inARow));
      setAnswer("");
      // the lines from a first try that failed; the fixed reply has them too
      setHelp(null);
      reload();
    });
  }

  function showMap() {
    const heading = document.getElementById("map")!;
    heading.focus({ preventScroll: true });
    // jumps without an animation, so there is no motion to reduce
    heading.scrollIntoView();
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
      className={question ? "outlined" : undefined}
      onClick={() => {
        if (answer.trim() && !window.confirm(LOSE_TEXT)) return;
        nextQuestion();
        askSection.current?.focus();
      }}
      disabled={busy !== null}
    >
      Next question
    </button>
  );

  // the server has answered once
  const awake = forGuests !== undefined || me !== undefined;
  const waiting = busy ?? (loading && !awake ? "load" : null);
  const readers = me ?? forGuests ?? NOT_KNOWN_YET;

  return (
    <main>
      <header>
        <div>
          <h1>Depth Map</h1>
          <p>A journal that asks one question at a time and maps the themes that keep coming back.</p>
        </div>
        <ThemeButton />
      </header>
      <section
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
          {reply && isSafeResponse(reply) && <SafeReply reply={reply} ref={safeReply} />}
          {reply && !isSafeResponse(reply) && (
            <>
              <AnalysisView analysis={reply.analysis} />
              <p className="saved">
                {reply.analysis.themes.length > 0
                  ? "Your answer is saved, and its themes are on the Map below. A theme gets a solid line once it has come up in at least 3 answers over at least 14 days."
                  : "Your answer is saved. No theme was found in it, so your Map stays as it was."}
                {reply.provider === "fake" &&
                  " The recorded reply below shows what an AI model wrote to another answer."}
                {reply.analysis.themes.length > 0 && (
                  <>
                    {" "}
                    <button type="button" className="text" onClick={showMap}>
                      See them on the Map
                    </button>
                  </>
                )}
              </p>
            </>
          )}
          {!reply && <p className="lead">This is a demo, so make the moment up.</p>}
          {question && (
            <form onSubmit={submit}>
              {question.framing && <p>{question.framing}</p>}
              <h2>
                <label htmlFor="answer">{question.text}</label>
              </h2>
              <textarea
                id="answer"
                ref={box}
                rows={4}
                maxLength={MAX_LETTERS}
                value={answer}
                // what is typed while an answer is on its way would go with it when the reply comes
                readOnly={busy === "answer"}
                onChange={(event) => setAnswer(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
                    event.currentTarget.form!.requestSubmit();
                  }
                }}
              />
              {answer.length >= MAX_LETTERS && (
                <p role="status" className="hint">
                  The box holds 5,000 characters. Anything after that was left out.
                </p>
              )}
              <div className="choices">
                <button type="submit" disabled={busy !== null || !answer.trim()}>
                  {busy === "answer" ? "Sending..." : "Send"}
                </button>
                {!reply && question.text === FIRST.text && !answer.trim() && (
                  <button
                    type="button"
                    className="text"
                    onClick={() => {
                      setAnswer(MADE_UP);
                      box.current?.focus();
                    }}
                  >
                    Fill in a made-up answer
                  </button>
                )}
                {reply && nextButton}
              </div>
            </form>
          )}
          {reply && !question && nextButton}
          {/* always on the page: it keeps its height, and a screen reader reads what appears in it */}
          <div role="status" className="waiting">
            {waiting && <Waiting key={waiting} what={waiting} awake={awake} />}
          </div>
          {(error || help) && (
            // one block, so a screen reader says all of it and a small phone scrolls to all of it
            <div ref={failed} role="alert">
              {error && <p className="error">{error}</p>}
              {help ? (
                <section aria-label="Help right now" className="panel">
                  <CrisisLines help={help} />
                </section>
              ) : (
                <p>
                  <Linked text={IN_DANGER} />
                </p>
              )}
            </div>
          )}
          {error && (loadFailed || (!question && !reply)) && (
            <button
              type="button"
              className="outlined"
              onClick={() => {
                (loadFailed ? load : nextQuestion)();
                askSection.current?.focus({ preventScroll: true });
              }}
            >
              Try again
            </button>
          )}
          <Recorded />
        </div>
        <Notice readers={readers} helpShown={help !== null} />
        {/* last, so that on a phone the notice with the crisis lines stays right under the box */}
        {answered && (
          <div className="answered">
            <h2>{answered.question}</h2>
            <blockquote>{answered.answer}</blockquote>
          </div>
        )}
      </section>
      <MapView map={map} error={mapError} onAction={act} />
      <footer>
        {me !== undefined && !signedOut && (
          // an answer on its way would be stored again under a new guest after a delete
          <fieldset disabled={busy !== null} className="plain">
            <YourData
              me={me}
              onDeleted={() => {
                setDeletes(deletes + 1);
                startOver();
              }}
              onLost={reload}
            />
            <Account
              me={me}
              offline={(me ?? forGuests)?.provider === "fake"}
              onCodeTried={reload}
              onMade={reload}
              onSignedIn={signedIn}
              onSignedOut={startOver}
            />
          </fieldset>
        )}
        {/* a new form after a delete, which takes the feedback too */}
        <FeedbackForm key={deletes} />
        <About readers={readers} />
        <a href="https://github.com/21Kart28/depth-map">Code on GitHub</a>
      </footer>
    </main>
  );
}
