"""Send the labeled answers in eval/themes.json through the API and score the themes it picks.

    python eval/run_themes.py          the offline keyword provider
    python eval/run_themes.py --real   the model in the settings (sends every answer to it),
                                       and saves the result in eval/results/, with a sheet of
                                       what it wrote back for people to rate
    python eval/run_themes.py --real --no-examples   the same, with the example answers taken out
                                       of the prompt, to see how much the score leans on them
    python eval/run_themes.py --url https://...   a running API, whichever provider it has

A running API stores each answer under a guest of its own, which is deleted right after.

The answers are synthetic and the labels are placeholders. The numbers say how the analysis does
on these sentences and nothing about real entries.
"""

import argparse
import csv
import json
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from statistics import median
from tempfile import mkdtemp

import httpx
from fastapi.testclient import TestClient
from real_run import call_table, prompt_label, real_provider, real_settings, save

from depthmap.api import create_app
from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.providers import LLMProvider, Reply
from depthmap.store_sqlite import SQLiteRepository
from depthmap.trace import summarize

CASES = Path(__file__).with_name("themes.json")
# this many words in a row shared with an example is more than chance phrases such as "I went to"
COPIED = 4
# a reply to the person turns "I" into "you", and it is still a copy
AS_YOU = {
    **dict.fromkeys(["i", "me", "we", "us"], "you"),
    **dict.fromkeys(["my", "our"], "your"),
    **{"am": "are", "was": "were", "i'm": "you're", "i'd": "you'd", "i've": "you've"},
}
FAULTS = ["talks about the person, not to them", "copies the answer", "asks a yes or no question"]
TURNS = r"\b(but|yet|still|even though)\b"
# what a person answers with 1 for yes or 0 for no about each reply; eval/rate_replies.py adds up
RULES = ["only what the answer says", "no advice, praise or diagnosis", "one open question on it"]


@dataclass
class Counts:
    right: int = 0
    wrong: int = 0
    missed: int = 0

    # None when there is nothing to divide by: 0.0 would say a code that was never picked
    # was picked wrongly
    @property
    def precision(self) -> float | None:
        picked = self.right + self.wrong
        return self.right / picked if picked else None

    @property
    def recall(self) -> float | None:
        labeled = self.right + self.missed
        return self.right / labeled if labeled else None


def score(pairs: list[tuple[set[str], set[str]]], codes: list[str]) -> tuple[dict, Counts]:
    """Counts per code, and summed over every code, from (labeled, picked) theme sets."""
    per_code = {code: Counts() for code in codes}
    for labeled, picked in pairs:
        for code in labeled | picked:
            if code in labeled and code in picked:
                per_code[code].right += 1
            elif code in picked:
                per_code[code].wrong += 1
            else:
                per_code[code].missed += 1
    total = Counts(
        sum(c.right for c in per_code.values()),
        sum(c.wrong for c in per_code.values()),
        sum(c.missed for c in per_code.values()),
    )
    return per_code, total


def words_in_a_row(one: str, other: str) -> int:
    """How long the longest run of words is that both texts have."""
    a, b = (re.findall(r"[\w']+", text.lower()) for text in (one, other))
    return SequenceMatcher(None, a, b, autojunk=False).find_longest_match().size


def split_by_example(
    scored: list[tuple[str, set[str], set[str]]], examples: dict[str, str]
) -> tuple[list[bool], list[bool]]:
    """Whether each label was found: first where the answer repeats the theme's example.

    The examples are in the model's prompt, so those labels are easier to find.
    """
    repeats, others = [], []
    for text, labeled, picked in scored:
        for code in sorted(labeled):
            alike = words_in_a_row(text, examples[code]) >= COPIED
            (repeats if alike else others).append(code in picked)
    return repeats, others


class NoExamples:
    """Passes calls on without the example answer that the prompt gives for each theme."""

    def __init__(self, provider: LLMProvider, examples: Iterable[str]):
        self.name = provider.name
        self.model = provider.model
        self._provider = provider
        self._examples = list(examples)

    def complete_json(self, system: str, user: str, schema) -> Reply:
        for example in self._examples:
            system = system.replace(f' Fits: "{example}"', "")
        return self._provider.complete_json(system, user, schema)


def copied_share(answer: str, reflection: str) -> float:
    """How much of the reflection is pieces of the answer, 3 or more words long."""
    a, b = (
        [AS_YOU.get(word, word) for word in re.findall(r"[\w']+", text.lower().replace("’", "'"))]
        for text in (answer, reflection)
    )
    pieces = SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
    return sum(piece.size for piece in pieces if piece.size >= 3) / (len(b) or 1)


def faults(answer: str, reflection: str, question: str) -> list[str]:
    """What a program can see is wrong with a reply. Whether it is true needs a person."""
    found = []
    if re.search(r"\bthe (user|person|writer)\b", reflection, re.IGNORECASE):
        found.append(FAULTS[0])
    if copied_share(answer, reflection) >= 0.8:
        found.append(FAULTS[1])
    if re.match(
        r"(do|did|does|is|are|was|were|have|has|had|can|could|will|would)\b", question, re.I
    ):
        found.append(FAULTS[2])
    return found


def adds_a_turn(answer: str, reflection: str) -> bool:
    """Whether the reflection sets things against each other in a word the answer does not have."""
    used, written = (set(re.findall(TURNS, text.lower())) for text in (reflection, answer))
    return bool(used - written)


def count_faults(replies: list[tuple[str, str, str, str]]) -> list[str]:
    """The faults in (id, answer, reflection, question) rows, and how long the reflections are."""
    found = [faults(*reply) for _, *reply in replies]
    lines = [f"- {fault}: {sum(fault in f for f in found)} of {len(replies)}" for fault in FAULTS]
    lines.append(f"- any of them: {sum(map(bool, found))} of {len(replies)}")
    # after the sum, which would not compare with the older result files if it had these two
    turns = sum(adds_a_turn(answer, back) for _, answer, back, _ in replies)
    lines.append(f"- adds a but, yet, still or even though: {turns} of {len(replies)}")
    opening = sum(row[3].lower().startswith("what did you notice") for row in replies)
    lines.append(f'- the question starts with "What did you notice": {opening} of {len(replies)}')
    lengths = [len(back.split()) / len(answer.split()) for _, answer, back, _ in replies]
    if not lengths:
        return lines
    lines.append(f"- words in the reflection for 100 in the answer: {100 * median(lengths):.0f}")
    return lines


def save_replies(
    path: Path, replies: list[tuple[str, str, str, str]], before: dict[str, str] | None = None
) -> None:
    """A sheet with each answer and what the model wrote back, and empty columns for a rating.

    before is what the person had seen or written before an answer, by the answer's id.
    """
    before = before or {}
    # with a byte order mark, or Excel shows curly quotes as three odd characters
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        sheet = csv.writer(file, lineterminator="\n")
        sheet.writerow(["id", "answer", "reflection", "question back", *RULES, "came before"])
        for reply in replies:
            sheet.writerow([*reply, *[""] * len(RULES), before.get(reply[0], "")])


def show(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--real", action="store_true")
    target.add_argument("--url")
    parser.add_argument("--no-examples", action="store_true")
    args = parser.parse_args()
    if args.no_examples and not args.real:
        parser.error("--no-examples changes the prompt of a real model, so it needs --real")
    examples = {code.id: code.example for code in load_codebook().codes}
    # one log line per request would bury the table
    logging.disable(logging.INFO)
    model = None
    if args.url:
        # a sleeping Render service takes about a minute to answer
        client = httpx.Client(base_url=args.url, timeout=120)
    else:
        settings = real_settings() if args.real else Settings(_env_file=None, provider="fake")
        repo = SQLiteRepository(str(Path(mkdtemp()) / "themes.db"))
        model = real_provider(settings)
        asked = NoExamples(model, examples.values()) if args.no_examples else model
        client = TestClient(create_app(settings, asked, repo))
    provider = client.get("/health").json()["provider"]

    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    scored, replies = [], []
    not_scored, different = [], []
    for case in cases:
        # one guest per case, so no answer is shown to the model next to another. A smoke guest
        # stays out of the usage counts
        token = client.post("/guests", json={"smoke": True}).json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        body = {"question_id": case["question_id"], "response": case["text"]}
        reply = client.post("/entries", json=body, headers=headers).json()
        # only on a running API: the table at the end needs the record of the calls
        if args.url:
            client.delete("/me", headers=headers)
        if "analysis" not in reply:
            # the app answers a stop at the cap with a 502, as if this one answer had failed
            if stop := getattr(model, "stop", None):
                raise SystemExit(str(stop))
            why = f"{reply['error']}: {reply['detail']}" if "error" in reply else "flagged as risk"
            not_scored.append(f"- {case['id']}: {why}")
            continue
        written = reply["analysis"]
        replies.append(
            (case["id"], case["text"], written["reflection"], written["follow_up_question"])
        )
        labeled, picked = set(case["themes"]), set(written["themes"])
        scored.append((case["text"], labeled, picked))
        if labeled != picked:
            extra = ", ".join(sorted(picked - labeled)) or "nothing"
            missed = ", ".join(sorted(labeled - picked)) or "nothing"
            different.append(f"- {case['id']}: added {extra}, missed {missed}")

    if not scored:
        raise SystemExit("no answer was scored, nothing saved")
    pairs = [(labeled, picked) for _, labeled, picked in scored]
    per_code, total = score(pairs, list(examples))
    title = f"## Theme agreement: {provider} provider, {len(pairs)} of {len(cases)} answers"
    if args.no_examples:
        title += ", example answers taken out of the prompt"
    lines = [
        title,
        "",
        "| code | labeled | picked | right | precision | recall |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for code, c in [*per_code.items(), ("all codes (micro)", total)]:
        labeled, picked = c.right + c.missed, c.right + c.wrong
        lines.append(
            f"| {code} | {labeled} | {picked} | {c.right} | {show(c.precision)} "
            f"| {show(c.recall)} |"
        )
    repeats, others = split_by_example(scored, examples)
    lines += [
        "",
        f"Labels where the answer shares {COPIED} or more words in a row with the theme's "
        f"example: found {sum(repeats)} of {len(repeats)}",
        f"All other labels: found {sum(others)} of {len(others)}",
    ]
    lines += ["", "What is wrong with the replies, as far as a program can see:"]
    lines += count_faults(replies)
    lines += ["", "Not scored:", *(not_scored or ["none"])]
    lines += ["", "Different from the labels:", *(different or ["none"])]
    if not args.url:
        lines += ["", *call_table(summarize(repo.list_model_calls(limit=1000)))]
    text = "\n".join(lines)
    print(text)
    if args.real:
        prompts = prompt_label("analysis") + (" without its examples" if args.no_examples else "")
        if settings.risk_classifier:
            prompts += ", " + prompt_label("risk check")
        # a name of its own, because pytest reads the newest themes file for the app's prompt
        name = "no-examples" if args.no_examples else "themes"
        path = save(name, settings.model, prompts, text)
        print(f"\nsaved {path}")
        if not args.no_examples:
            sheet = path.with_name(path.name.replace("themes", "replies", 1)).with_suffix(".csv")
            save_replies(sheet, replies)
            print(f"saved {sheet}, to be rated by hand")


if __name__ == "__main__":
    main()
