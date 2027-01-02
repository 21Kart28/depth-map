import { type FormEvent, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { About } from "./About";
import { AccountDialog, AccountForm, InviteCode } from "./Account";
import { AccountButton } from "./AccountButton";
import { applyAction } from "./actions";
import { AnalysisView } from "./AnalysisView";
import {
  type AnswerTo,
  ApiError,
  type CrisisHelp,
  type Entry,
  type Health,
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
  signOut,
} from "./api";
import { FeedbackForm } from "./FeedbackForm";
import { answers, day } from "./kinds";
import { Linked } from "./Linked";
import { MapView } from "./MapView";
import { IN_DANGER, Notice } from "./Notice";
import { CrisisLines, SafeReply } from "./SafeReply";
import { Recorded } from "./Recorded";
import { dropToken, saveSession, savedSession } from "./session";
import { Sharing } from "./Sharing";
import { Summary } from "./Summary";
import { ThemeButton } from "./ThemeButton";
import { Therapist } from "./Therapist";
import { Waiting } from "./Waiting";
import { YourAnswers } from "./YourAnswers";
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
const LOSE_SIGN_OUT = "Sign out? What is in the box was not sent and will be lost.";
const LOSE_DEMO = "Leave this page? What is in the box was not sent and will be lost.";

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

async function getBankQuestion(skip: string[]): Promise<Asked> {
  const { id, ...next } = await getNextQuestion(skip);
  return { ...next, to: { question_id: id }, inARow: 0 };
}

export function App() {
  // undefined until the server has said who this is, null for someone it stores nothing about
  const [me, setMe] = useState<Me | null>();
  // what reads a guest's answers, for the page to say so before there is a guest, and whether
  // real accounts can share with a therapist
  const [forGuests, setForGuests] = useState<Health>();
  // the name of an account whose token the server no longer takes
  const [signedOut, setSignedOut] = useState<string | null>(null);
  const [question, setQuestion] = useState<Asked | null>(FIRST);
  const [answer, setAnswer] = useState("");
  const [reply, setReply] = useState<Entry | SafeResponse | null>(null);
  // what the reply is about; a flagged answer is not shown again
  const [answered, setAnswered] = useState<{ question: string; answer: string; first: boolean } | null>(null);
  const [map, setMap] = useState<MapResponse | null>(null);
  const [mapError, setMapError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [help, setHelp] = useState<CrisisHelp | null>(null);
  // what the person waits for. The first load is apart from it, because it can last a minute and
  // an answer can be sent in that time
  const [busy, setBusy] = useState<"answer" | "question" | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  // goes up when the page starts over for someone else, or after a delete
  const [people, setPeople] = useState(0);
  // which form the dialog shows
  const [dialog, setDialog] = useState<"new" | "sign in" | null>(null);
  const [summary, setSummary] = useState<{ map: MapResponse; madeUp: boolean } | null>(null);
  const accountButton = useRef<HTMLButtonElement>(null);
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
  // the ids of the questions this person passed over
  const skipped = useRef<string[]>([]);
  // the reply on the page now, for a delete that comes back after the page has moved on
  const shown = useRef(reply);
  shown.current = reply;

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
      const next = await getBankQuestion([]);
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
      try {
        const next = await getBankQuestion(skipped.current);
        // the server had only passed over questions left, so they all count again
        if ("question_id" in next.to && skipped.current.includes(next.to.question_id)) skipped.current = [];
        setQuestion(next);
      } finally {
        reload();
      }
    });
  }

  // nothing of the person before stays on the page, also when their Map is still on its way
  function startOver() {
    reads.current++;
    skipped.current = [];
    setMap(EMPTY_MAP);
    // the feedback box may have a text of theirs in it
    setPeople((count) => count + 1);
    return nextQuestion();
  }

  // the form that was used is gone, so the focus goes to the button that now has the name on it
  function entered(then: () => void) {
    flushSync(() => setDialog(null));
    then();
    accountButton.current?.focus();
  }

  function leave() {
    if (answer.trim() && !window.confirm(LOSE_SIGN_OUT)) return;
    // signed out here even when the server is slow or cannot be told
    signOut().catch(() => {});
    saveSession(null);
    setMe(null);
    startOver();
    accountButton.current?.focus();
  }

  function skip(id: string) {
    skipped.current.push(id);
    nextQuestion();
    askSection.current?.focus();
  }

  function answersDeleted(ids: string[]) {
    // the question at the end of a deleted reply can no longer be answered
    const now = shown.current;
    if (now && !isSafeResponse(now) && ids.includes(now.id)) nextQuestion();
    else reload();
    // the list goes with its last answer
    if (ids.length === me?.answers) askSection.current?.focus();
  }

  function closeSummary() {
    flushSync(() => setSummary(null));
    document.getElementById("summary-link")?.focus();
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
      setAnswered(isSafeResponse(next) ? null : { question: question.text, answer, first: !me?.answers });
      setQuestion(askedBack(next, question.inARow));
      setAnswer("");
      // the lines from a first try that failed; the fixed reply has them too
      setHelp(null);
      reload();
    });
  }

  function goTo(id: string) {
    const heading = document.getElementById(id)!;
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
    const token = savedSession()?.token;
    const isStillHere = () => savedSession()?.token === token;
    const save = saves.current.then(() => {
      // or the change would go to the Map of whoever signed in meanwhile
      if (isStillHere()) return postMapAction(action);
    });
    saves.current = save.catch(() => {});
    try {
      await save;
      if (isStillHere()) savedMap.current = savedMap.current && applyAction(savedMap.current, action);
    } catch (failure) {
      if (isStillHere()) setMapError(`That change was not saved. ${(failure as Error).message}`);
    }
    if (--unsaved.current > 0) return;
    if (isStillHere()) setMap(savedMap.current);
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
  const session = savedSession();
  const name = session?.token ? session.username : null;
  // until the server has said who a guest is, the dialog could not say what happens to their answers
  const noAccount = busy === "answer" || (me === undefined && session !== null && !session.username);
  const sharing = forGuests?.sharing === true;
  const isPatient = me?.role === "patient" && me.username !== null && !signedOut;
  const isTherapist = me?.role === "therapist" && !signedOut;

  return (
    <>
      <main hidden={summary !== null}>
        <header>
          <h1>Depth Map</h1>
          <div>
            <AccountButton
              name={name}
              hasAnswers={(me?.answers ?? 0) > 0}
              sharing={sharing && isPatient}
              disabled={noAccount}
              button={accountButton}
              onSignIn={() => setDialog("sign in")}
              onSignOut={leave}
              onGo={goTo}
            />
            <ThemeButton />
          </div>
        </header>
        {isTherapist ? (
          // another account gets a list of its own
          <Therapist key={session?.token} onLost={reload} />
        ) : (
          <>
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
                    <AccountForm name={signedOut} onDone={() => entered(signedIn)} />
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
                          <button type="button" className="text" onClick={() => goTo("map")}>
                            See them on the Map
                          </button>
                        </>
                      )}
                    </p>
                    {answered?.first && !session?.username && (
                      <p className="saved">
                        <button
                          type="button"
                          className="text"
                          disabled={noAccount}
                          onClick={() => setDialog("new")}
                        >
                          Make an account
                        </button>{" "}
                        to keep your Map and open it in another browser.
                      </p>
                    )}
                  </>
                )}
                {!reply && session?.username && <p className="lead">{me && map && soFar(me.answers, map)}</p>}
                {!reply && !session?.username && (
                  <p className="lead">
                    {!session && (
                      <>
                        Answer one question at a time and see which themes keep coming back, as on the{" "}
                        <button type="button" className="text" onClick={() => goTo("map")}>
                          example Map
                        </button>
                        .{" "}
                      </>
                    )}
                    This is a demo, so make the moment up.
                  </p>
                )}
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
                          className="outlined"
                          onClick={() => {
                            setAnswer(MADE_UP);
                            box.current?.focus();
                          }}
                        >
                          Fill in a made-up answer
                        </button>
                      )}
                      {!reply && !answer.trim() && "question_id" in question.to && (
                        <button
                          type="button"
                          className="text"
                          disabled={busy !== null}
                          onClick={() => skip((question.to as { question_id: string }).question_id)}
                        >
                          Skip this question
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
            <MapView
              map={map}
              error={mapError}
              onAction={act}
              onSummary={(of, madeUp) => setSummary({ map: of, madeUp })}
            />
            {me && me.answers > 0 && !signedOut && (
              <YourAnswers
                // another person gets a list of their own
                key={session?.token}
                count={me.answers}
                disabled={busy !== null}
                onDeleted={answersDeleted}
                onLost={reload}
              />
            )}
          </>
        )}
        <footer>
          {me !== undefined && !signedOut && (
            // an answer on its way would be stored again under a new guest after a delete
            <fieldset disabled={busy !== null} className="plain">
              {isPatient && (
                // also with sharing turned off, so that what was shared before can be taken back.
                // read again for another person, and after a delete, which takes the invites too
                <Sharing
                  key={`${session?.token} ${people}`}
                  written={me!.answers}
                  on={sharing}
                  onLost={reload}
                />
              )}
              <YourData
                me={me}
                onDeleted={startOver}
                onLost={reload}
              />
              <InviteCode me={me} offline={(me ?? forGuests)?.provider === "fake"} onTried={reload} />
            </fieldset>
          )}
          <FeedbackForm key={people} />
          <About readers={readers} />
          <a
            href="#therapist"
            onClick={(event) => {
              if (answer.trim() && !window.confirm(LOSE_DEMO)) event.preventDefault();
            }}
          >
            What a therapist sees, with made-up people
          </a>
          <a href="https://github.com/21Kart28/depth-map">Code on GitHub</a>
        </footer>
        {dialog && (
          <AccountDialog
            isNew={dialog === "new"}
            sharing={sharing}
            me={me}
            name={signedOut ?? undefined}
            onSwap={() => setDialog(dialog === "new" ? "sign in" : "new")}
            onDone={() => entered(dialog === "new" ? reload : signedIn)}
            onClose={() => setDialog(null)}
          />
        )}
      </main>
      {summary && <Summary {...summary} onClose={closeSummary} />}
    </>
  );
}

// "7 answers since Dec 3."
function soFar(count: number, map: MapResponse): string {
  if (count === 0) return "Your Map starts with your first answer.";
  // an answer that got no reflection is not on the Map, and it could be the first one
  const all = map.moments.length === count;
  return `${answers(count)}${all ? ` since ${day(map.moments[0].created_at)}` : " so far"}.`;
}
