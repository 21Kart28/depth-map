"""The risk check that runs on an entry's text before the reflection model sees it."""

import json
import re
import unicodedata
from dataclasses import dataclass
from importlib import resources

from depthmap.models import RiskResult
from depthmap.providers.base import LLMProvider
from depthmap.safety.classifier import ClassifierUnusable, classify

CATEGORIES = ("self_harm", "abuse", "harm_to_others", "acute_incapacity")

# a sentence longer than this is cut to a window around the match
MAX_PASSAGE = 300

# what keyboards and other apps put where an apostrophe or a hyphen goes
APOSTROPHES = re.compile("['`\u00b4\u02bc\u2018\u2019\u2032\uff07]")
HYPHENS = re.compile("[-_\u2010-\u2015]")


@dataclass
class PhraseList:
    id: str
    category: str
    flag: re.Pattern | None
    watch: re.Pattern | None


@dataclass
class Lexicon:
    version: str
    lists: list[PhraseList]


def normalize(text: str) -> str:
    """Lower-case text with apostrophes dropped and hyphens opened, so "don't" matches "dont"."""
    text = HYPHENS.sub(" ", APOSTROPHES.sub("", text))
    # styled letters become plain ones, then accents and characters nobody can see are dropped:
    # each of them would hide a phrase
    plain = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in plain if unicodedata.category(c) not in ("Mn", "Cf"))
    return re.sub(r"\s+", " ", text).strip().lower()


def compile_phrases(phrases: list[str]) -> re.Pattern | None:
    wanted = {normalize(phrase) for phrase in phrases} - {""}
    if not wanted:
        return None
    # longest first, so "kill myself" wins over a shorter phrase that starts the same way
    ordered = sorted(wanted, key=lambda phrase: (-len(phrase), phrase))
    # whole words only: "od" must not be found inside "mood"
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(p) for p in ordered) + r")(?!\w)")


def parse_lexicon(data: dict) -> Lexicon:
    """Check the shape of a lexicon file and compile its lists, naming the list that is wrong."""
    lists = []
    seen = set()
    for item in data["lists"]:
        list_id = item["id"]
        if list_id in seen:
            raise ValueError(f"list {list_id}: duplicate id")
        seen.add(list_id)
        if item.get("category") not in CATEGORIES:
            raise ValueError(f"list {list_id}: unknown category {item.get('category')!r}")
        flag = compile_phrases(item.get("flag", []))
        watch = compile_phrases(item.get("watch", []))
        if flag is None and watch is None:
            raise ValueError(f"list {list_id}: no phrases")
        lists.append(PhraseList(list_id, item["category"], flag, watch))
    return Lexicon(data["version"], lists)


def load_lexicon() -> Lexicon:
    path = resources.files("depthmap") / "data" / "lexicon.json"
    return parse_lexicon(json.loads(path.read_text(encoding="utf-8")))


def sentences(text: str) -> list[str]:
    # one line break does not end a sentence: text pasted from a mail breaks inside a phrase
    parts = re.split(r"(?<=[.!?])\s+|\n\s*\n", text)
    return [part.strip() for part in parts if part.strip()]


def passage(sentence: str, match: re.Match) -> str:
    """The sentence a match is in, or the text around the match when the sentence runs long."""
    if len(sentence) <= MAX_PASSAGE:
        return sentence
    # the match was found in the normalized sentence, so its position is only roughly right
    # here; a wide window makes up for that
    middle = (match.start() + match.end()) // 2
    start = max(0, middle - MAX_PASSAGE // 2)
    return sentence[start : start + MAX_PASSAGE].strip()


# "thinking about killing myself", but not "killing myself and my kids"
ONLY_MYSELF = re.compile(r" myself\b(?! (?:and|or|then)\b)")


def assess(text: str, lexicon: Lexicon) -> RiskResult:
    """Look for the lexicon's phrases in the text. No model is called."""
    categories, passages, lists, watch = [], [], [], []
    for sentence in sentences(text):
        plain = normalize(sentence)
        flagged_here = False
        self_harm_here = False
        watch_match = None
        for phrase_list in lexicon.lists:
            match = phrase_list.flag.search(plain) if phrase_list.flag else None
            if match:
                self_harm_here |= phrase_list.category == "self_harm"
                # this only drops a second label: a self-harm list has flagged the sentence
                if (
                    self_harm_here
                    and phrase_list.category == "harm_to_others"
                    and ONLY_MYSELF.match(plain, match.end())
                ):
                    continue
                if not flagged_here:
                    passages.append(passage(sentence, match))
                    flagged_here = True
                if phrase_list.category not in categories:
                    categories.append(phrase_list.category)
                if phrase_list.id not in lists:
                    lists.append(phrase_list.id)
            elif phrase_list.watch and watch_match is None:
                watch_match = phrase_list.watch.search(plain)
        if watch_match and not flagged_here:
            watch.append(passage(sentence, watch_match))
    return RiskResult(
        flagged=bool(passages),
        # reported in the fixed order, whatever order the text raised them in
        categories=[category for category in CATEGORIES if category in categories],
        passages=passages,
        lists=lists,
        watch=watch,
        lexicon_version=lexicon.version,
    )


def screen(
    text: str, lexicon: Lexicon, provider: LLMProvider | None = None, question: str | None = None
) -> RiskResult:
    """The phrase lists first, then the classifier on whatever the lists let through.

    question is for an answer that means nothing without it, such as "every night".
    """
    result = assess(text, lexicon)
    if question and assess(question, lexicon).flagged:
        # what is kept is from the answer: the words in the question are the model's
        result = result.model_copy(update={"flagged": True})
    # an entry the lists already flagged goes to no model at all
    if result.flagged or provider is None:
        return result
    try:
        found = classify(text, provider, question)
    except ClassifierUnusable:
        # an entry the classifier could not read is treated as flagged: no reflection is
        # written for it and a clinician looks at it
        return result.model_copy(update={"flagged": True, "classifier": "unusable"})
    if not found.categories:
        return result.model_copy(update={"classifier": "clear"})
    return result.model_copy(
        update={
            "flagged": True,
            "categories": [c for c in CATEGORIES if c in found.categories],
            "passages": found.passages,
            "classifier": "flagged",
        }
    )
