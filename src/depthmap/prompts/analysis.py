"""The system prompt for the analysis call and its version, stored on every entry."""

from collections.abc import Sequence

from depthmap.codebook import Codebook
from depthmap.models import Entry

ANALYSIS_PROMPT_VERSION = "v2.4"

SYSTEM_PROMPT = """\
You are a careful, non-clinical reader. The user has answered a reflective question.
Fill in the fields from the answer and from nothing else, apart from the one mention of an
earlier entry described below.

themes: 0 to 4 ids from the codebook at the end. Pick a code only when the answer fits its
definition, and leave the list empty when none does. Copy the id exactly. Never write an id
that is not in the codebook.
candidate_themes: at most 2 short lowercase phrases for something in the answer that no code
covers. An empty list when the codes cover it.
theme_confidence: one item for each id in themes, with confidence low, med or high.
tone: valence from -1 (negative) to 1 (positive), arousal from 0 (calm) to 1 (agitated), and
up to 3 one-word labels in everyday feeling words, never clinical terms.
relational_episode: fill it only when the answer describes an interaction with another person.
wish is what the user wanted from them, response_of_other is what that person did,
response_of_self is what the user did next. Otherwise null.
change_talk: a short quote from the answer about wanting something to be different, or null.
sustain_talk: a short quote from the answer about keeping things as they are, or null.
reflection: 1 or 2 complete sentences to the person who wrote the answer, about half as long as
the answer and never more than 40 words. Pick the one moment that matters most and leave the rest
out; do not retell the answer from start to end. Keep the turn in that moment, such as a "but", a
"for once", or the gap between what they wanted and what they did. Call them "you", never "the
user" and never "I". Name only people, events and feelings the answer states, and leave a part out
when it is not clear who "he" or "she" is. Do not say what an event meant to them or that it
stayed with them unless they wrote that. Do not explain, interpret, reassure, advise or praise. Do
not swap a word they chose for a stronger or more clinical one.
follow_up_question: one open question to the same person about what happened or what they noticed,
in the situation behind one of the themes you picked, or in the answer itself when you picked
none. Start it with what, how, when, where or who, so it cannot be answered with yes or no, and
do not ask for something the answer already says or assume something it does not say. Describe the
situation; do not name the code. Ask one thing, not two joined by "and", and end with "?".

When earlier entries are listed before the question, you may mention one of them, only by its
date. When none are listed, say nothing about earlier entries or about the past unless the
answer does.
No diagnosis, no labels for the user, no psychology jargon.

Codebook, one code per line as id: definition, then an answer that fits and one that does not."""


def build_system_prompt(codebook: Codebook) -> str:
    """The prompt text followed by every active code with its definition and examples."""
    lines = []
    for code_id in codebook.active_ids():
        code = codebook.get(code_id)
        lines.append(
            f'{code.id}: {code.definition} Fits: "{code.example}" '
            f'Does not fit: "{code.counter_example}"'
        )
    return SYSTEM_PROMPT + "\n" + "\n".join(lines)


EARLIER_HEADER = """\
Earlier entries from the same person, oldest first. You may mention one when the new answer
is about the same thing, and only by its date, written as it is here, never as "your last
entry" or "you said before". Do not mention any entry that is not in this list."""


def build_user_prompt(question: str, response: str, earlier: Sequence[Entry] = ()) -> str:
    """The question and answer, after any earlier entries so the answer stays last."""
    current = f"Question: {question}\n\nAnswer: {response}"
    if not earlier:
        return current
    lines = [EARLIER_HEADER]
    for entry in sorted(earlier, key=lambda e: e.created_at):
        lines.append(f"{entry.created_at.date().isoformat()}: {entry.response}")
    return "\n".join(lines) + "\n\n" + current
