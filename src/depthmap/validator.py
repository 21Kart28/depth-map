"""Checks a model reply for wording the schema cannot catch, using data/banned_terms.json."""

import json
import logging
import re
from dataclasses import dataclass
from importlib import resources

from depthmap.models import AnalysisOutput

logger = logging.getLogger(__name__)

CATEGORIES = {"advice", "diagnosis", "reassurance", "praise", "date"}

# the person's words as they sound when said back to them
AS_YOU = {
    **dict.fromkeys(["i", "me", "we", "us"], "you"),
    **dict.fromkeys(["my", "our"], "your"),
    **{"am": "are", "i'm": "you're", "i'd": "you'd", "i've": "you've", "i'll": "you'll"},
    **{"we're": "you're", "we'd": "you'd", "we've": "you've", "we'll": "you'll"},
    **{"myself": "yourself", "ourselves": "yourselves"},
}
# these can be plain facts, "you have to be up at five". Any other words of advice, such as
# "you should", may only come back as something that was said or thought
FACT = re.compile(
    r"you (have|need) to|you should(n't)? have"
    r"|((you|he|she|they)('d|'ll)?|would|to) (try|consider) "
)
SAID = (
    r"(say|says|said|saying|tell|tells|told|telling|think|thinks|thought|feel|feels|felt|wrote"
    r"|asked|suggested|advised|insist|insists|insisted)"
)
# with the person who said it, or "it is fair to say you should" would pass
PERSON_SAID = rf"\b(you|he|she|they|your \w+) {SAID}( (you|yourself|him|her|them|that))*[ :\"“]*$"
# a sentence with one of these does not state a fact about the person who wrote it
UNSURE = re.compile(
    rf"\b({SAID}|shout\w*|yell\w*|according|if|whether|wonder\w*|maybe|perhaps|not|never)\b"
    r"|n't\b|\?"
)


@dataclass
class Rule:
    id: str
    category: str
    patterns: list[re.Pattern]
    message: str
    allowed_from_context: bool = False
    allowed_as_repeat: bool = False


@dataclass
class Violation:
    rule_id: str
    category: str
    message: str


def parse_rules(data: dict) -> list[Rule]:
    """Check the shape of a rules file and compile its patterns, naming the rule that is wrong."""
    rules = []
    for item in data["rules"]:
        rule_id = item["id"]
        if item.get("category") not in CATEGORIES:
            raise ValueError(f"rule {rule_id}: unknown category {item.get('category')!r}")
        patterns = []
        for pattern in item["patterns"]:
            try:
                patterns.append(re.compile(pattern, re.IGNORECASE))
            except re.error as error:
                raise ValueError(f"rule {rule_id}: bad pattern {pattern!r}") from error
        rules.append(
            Rule(
                id=rule_id,
                category=item["category"],
                patterns=patterns,
                message=item["message"],
                allowed_from_context=item.get("allowed_from_context", False),
                allowed_as_repeat=item.get("allowed_as_repeat", False),
            )
        )
    return rules


def load_rules() -> list[Rule]:
    path = resources.files("depthmap") / "data" / "banned_terms.json"
    return parse_rules(json.loads(path.read_text(encoding="utf-8")))


def in_context(words: str, context: str) -> bool:
    """True if words appear whole in context, so "march 3" is not found inside "march 31"."""
    # an ending like the "rd" of "march 3rd" still counts as the same date
    return re.search(rf"(?<!\w){re.escape(words)}(st|nd|rd|th)?(?!\w)", context) is not None


def plain(text: str) -> str:
    return text.lower().replace("’", "'")


def sentence_before(text: str, start: int) -> str:
    return re.split(r"[.!?\n]", text[:start])[-1]


def sentence_around(text: str, match: re.Match) -> str:
    rest = re.match(r"[^.!?\n]*[.!?]?", text[match.end() :]).group()
    return sentence_before(text, match.start()) + match.group() + rest


def repeats(match: re.Match, context: str) -> bool:
    """True if a match says back what the person wrote, with "I" read as "you"."""
    context = re.sub(r"[\w']+", lambda m: AS_YOU.get(m.group(), m.group()), plain(context))
    # with the next two words, or "I have to get up" would let "you have to call her" through
    after = re.match(r"(\s+[\w'’]+){0,2}", match.string[match.end() :]).group()
    words = plain(match.group() + after)
    found = list(re.finditer(rf"(?<![\w']){re.escape(words)}(?![\w'])", context))
    before = plain(sentence_before(match.string, match.start()))
    if found and re.search(PERSON_SAID, before):
        return True
    if not FACT.match(words):
        return False
    if not words.startswith(("you have", "you need")):
        return bool(found)
    # "my sister said I have to leave" must not come back as "you have to leave"
    return any(not UNSURE.search(sentence_around(context, m)) for m in found)


def find_violations(output: AnalysisOutput, rules: list[Rule], context: str) -> list[Violation]:
    """The rules a reply breaks, at most one violation per rule. context is the client's text."""
    # change_talk and sustain_talk are left out: they are quotes of the client, not model wording
    text = "\n".join(
        [
            output.reflection,
            output.follow_up_question,
            *output.candidate_themes,
            *output.tone.labels,
        ]
    )
    return find_wording(text, rules, context)


def find_wording(text: str, rules: list[Rule], context: str) -> list[Violation]:
    context = context.lower()
    violations = []
    for rule in rules:
        # every match is looked at, so a date from the answer cannot hide one that is not in it
        found = [m for p in rule.patterns for m in p.finditer(text)]
        if rule.allowed_from_context:
            found = [m for m in found if not in_context(m.group().lower(), context)]
        if rule.allowed_as_repeat:
            found = [m for m in found if not repeats(m, context)]
        if found:
            # the rule id is logged, never the matched words, which can be the client's own
            logger.info("rule %s (%s) matched", rule.id, rule.category)
            violations.append(Violation(rule.id, rule.category, rule.message))
    return violations
