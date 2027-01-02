import { useEffect, useRef, useState } from "react";
import {
  type AnswerTo,
  ApiError,
  type CrisisHelp,
  type Entry,
  type Health,
  type Readers,
  type SafeResponse,
  TOO_LATE,
  getHealth,
  getNextQuestion,
  isSafeResponse,
  isUnknownToken,
  newGuest,
  postEntry,
  signOut,
} from "../api";
import { chooseGuest, choseGuest, dropToken, saveSession, savedSession } from "../session";
import { useTalk } from "../voice";
import { usePerson } from "./usePerson";

// the server takes no more than this many in a row
const MAX_FOLLOW_UPS = 2;
export const MAX_LETTERS = 5000;
// an answer can be sent before the server has said what reads it, so until then the page tells of
// the case where it goes to a company
const NOT_KNOWN_YET: Readers = { provider: "anthropic", risk_check: "anthropic" };
const LOSE_TEXT = "Go to the next question? What is in the box was not sent and will be lost.";
const LOSE_SIGN_OUT = "Sign out? What is in the box was not sent and will be lost.";

// the question the answer box is for. inARow counts the follow-ups up to this one
export type Asked = { text: string; framing?: string; to: AnswerTo; inARow: number };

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
  // someone with a therapist gets none
  if (!text) return null;
  return { text, to: { follow_up_to: reply.id }, inARow: inARow + 1 };
}

async function getBankQuestion(skip: string[]): Promise<Asked> {
  const { id, ...next } = await getNextQuestion(skip);
  return { ...next, to: { question_id: id }, inARow: 0 };
}

export type Journal = ReturnType<typeof useJournal>;

// everything the screens show and do. It lives above them, so that nothing is lost on the way from
// one to the next
export function useJournal() {
  const person = usePerson();
  const { me, map, signedOut, refresh } = person;
  // past the sign-in screen: with an account, or without one by choice
  const [inside, setInside] = useState(() => Boolean(savedSession()?.token) || choseGuest());
  // what the sign-in screen says to someone who just left
  const [farewell, setFarewell] = useState("");
  // what reads a guest's answers, for the page to say so before there is a guest, and whether
  // real accounts can share with a therapist
  const [forGuests, setForGuests] = useState<Health>();
  const [question, setQuestion] = useState<Asked | null>(FIRST);
  const [answer, setAnswer] = useState("");
  // the box has words that were spoken, which the person should read before they send them
  const [isSpoken, setIsSpoken] = useState(false);
  // here and not in Today, so that the last words still get into the box from another screen
  const talk = useTalk({
    onText: (text) => {
      addText(text);
      setIsSpoken(true);
    },
  });
  const [reply, setReply] = useState<Entry | SafeResponse | null>(null);
  // what the reply is about; a flagged answer is not shown again
  const [answered, setAnswered] = useState<{ question: string; answer: string; first: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [help, setHelp] = useState<CrisisHelp | null>(null);
  // what the person waits for. The first load is apart from it, because it can last a minute and
  // an answer can be sent in that time
  const [busy, setBusy] = useState<"answer" | "question" | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  // goes up when the page starts over for someone else, or after a delete
  const [people, setPeople] = useState(0);
  const box = useRef<HTMLTextAreaElement>(null);
  // goes up with each answer sent and each next question, so that what was asked for before it
  // changes nothing when it comes in late
  const turns = useRef(0);
  // the ids of the questions this person passed over
  const skipped = useRef<string[]>([]);
  // what is on the page now, for a request that comes back after the page has moved on
  const now = useRef({ answer, reply, isTalking: false });
  now.current = { answer, reply, isTalking: talk.state !== "off" };
  // the reply that has had the focus, which it gets once
  const seen = useRef<Entry | SafeResponse | null>(null);

  async function run(what: "answer" | "question", step: () => Promise<void>) {
    const turn = ++turns.current;
    setBusy(what);
    setError(null);
    setLoadFailed(false);
    setHelp(null);
    try {
      await step();
    } catch (failure) {
      if (what === "question" && turn !== turns.current) return;
      showHelp(failure);
      setError((failure as Error).message);
      if (what === "answer") box.current?.focus({ preventScroll: true });
    } finally {
      if (turn === turns.current) setBusy(null);
    }
  }

  // help from an earlier try stays when the next one fails without any
  function showHelp(failure: unknown) {
    if (failure instanceof ApiError && failure.help) setHelp(failure.help);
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
      // writing an answer to it
      const isFree = !now.current.answer.trim() && !now.current.isTalking;
      if (turn === turns.current && isFree) setQuestion(next);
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

  // an empty box under this question, and nothing of the one before
  function turnTo(next: Asked | null) {
    // what is still being said would land in the next question's box, or after the person has left
    talk.cancel();
    setIsSpoken(false);
    setReply(null);
    setAnswered(null);
    setQuestion(next);
    setAnswer("");
  }

  function nextQuestion() {
    return run("question", async () => {
      const turn = turns.current;
      turnTo(null);
      try {
        const next = await getBankQuestion(skipped.current);
        // the server had only passed over questions left, so they all count again
        if ("question_id" in next.to && skipped.current.includes(next.to.question_id)) skipped.current = [];
        if (turn === turns.current) setQuestion(next);
      } finally {
        reload();
      }
    });
  }

  // false when the person would rather keep what is in the box
  function goOn(): boolean {
    if (answer.trim() && !window.confirm(LOSE_TEXT)) return false;
    nextQuestion();
    return true;
  }

  function skip() {
    if (question && "question_id" in question.to) skipped.current.push(question.to.question_id);
    nextQuestion();
  }

  // nothing of the person before stays on the page
  function forget() {
    person.forget();
    skipped.current = [];
    setPeople((count) => count + 1);
  }

  function startOver() {
    forget();
    return nextQuestion();
  }

  // back to the sign-in screen, as at a first visit
  function out(words: string) {
    saveSession(null);
    chooseGuest(false);
    history.replaceState(null, "", location.pathname);
    forget();
    person.setMe(null);
    person.setSignedOut(null);
    turns.current++;
    setBusy(null);
    setError(null);
    setHelp(null);
    turnTo(FIRST);
    setFarewell(words);
    setInside(false);
  }

  function leave() {
    if (answer.trim() && !window.confirm(LOSE_SIGN_OUT)) return;
    // signed out here even when the server is slow or cannot be told
    signOut().catch(() => {});
    out("You are signed out.");
  }

  function goOnAsGuest() {
    saveSession(null);
    chooseGuest(true);
    person.setSignedOut(null);
    setError(null);
    setInside(true);
    if (loadFailed) load();
  }

  // a guest who made an account keeps the page as it is, with the answers and the Map
  function madeAccount() {
    chooseGuest(false);
    setInside(true);
    setError(null);
    return reload();
  }

  function signedIn() {
    chooseGuest(false);
    setInside(true);
    // a follow-up question stays open only for the account that was asked
    const sameName = signedOut !== null && savedSession()?.username === signedOut;
    person.setSignedOut(null);
    if ((reply && !sameName) || !answer.trim()) return startOver();
    person.forget();
    setError(null);
    setHelp(null);
    return reload();
  }

  function answersDeleted(ids: string[]) {
    person.dropEntries(ids);
    // the question at the end of a deleted reply can no longer be answered
    const { reply } = now.current;
    if (reply && !isSafeResponse(reply) && ids.includes(reply.id)) nextQuestion();
    else reload();
  }

  // what was said, after what is in the box already
  function addText(text: string) {
    setAnswer((typed) => [typed.trimEnd(), text.trim()].filter(Boolean).join(" ").slice(0, MAX_LETTERS));
  }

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
        person.setSignedOut(session.username);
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

  function send() {
    talk.cancel();
    if (!question || busy) return;
    if (!answer.trim()) return box.current?.focus();
    run("answer", async () => {
      const next = await sendAnswer(question.to);
      setReply(next);
      setAnswered(isSafeResponse(next) ? null : { question: question.text, answer, first: !me?.answers });
      setQuestion(askedBack(next, question.inARow));
      setAnswer("");
      setIsSpoken(false);
      // the lines from a first try that failed; the fixed reply has them too
      setHelp(null);
      reload();
    });
  }

  useEffect(() => {
    // older versions of the page kept an id here that opened someone's answers
    localStorage.removeItem("depthmap-client-id");
    load();
  }, []);

  // the server has answered once
  const awake = forGuests !== undefined || me !== undefined;
  const session = savedSession();

  return {
    inside,
    farewell,
    name: session?.token ? session.username : null,
    // the name other people see, or the one for signing in
    shownName: me?.name ?? (session?.token ? session.username : null),
    // tells one person's screens from the next one's
    token: session?.token ?? null,
    me,
    map,
    mapError: person.mapError,
    entries: person.entries,
    signedOut,
    sharing: forGuests?.sharing === true,
    isTherapist: session?.side === "therapist" && !signedOut,
    // which screens this person has. Kept with the token, and right again once the server answers
    side: session?.side ?? "journal",
    readers: me ?? forGuests ?? NOT_KNOWN_YET,
    // the keyword program answers this person, so an invite code would change something
    offline: (me ?? forGuests)?.provider === "fake",
    // until the server has said who a guest is, the form could not say what happens to their answers
    noAccount: busy === "answer" || (me === undefined && session !== null && !session.username),
    question,
    answer,
    reply,
    answered,
    error,
    help,
    busy,
    waiting: busy ?? (loading && !awake ? ("load" as const) : null),
    awake,
    canRetry: error !== null && (loadFailed || (!question && !reply)),
    people,
    box,
    talk,
    isSpoken,
    seen,
    setAnswer,
    send,
    skip,
    goOn,
    retry: () => (loadFailed ? load : nextQuestion)(),
    change: person.change,
    readEntries: person.readEntries,
    answersDeleted,
    allAnswersDeleted: startOver,
    everythingDeleted: () => out("Everything is deleted."),
    reload,
    leave,
    goOnAsGuest,
    madeAccount,
    signedIn,
  };
}
