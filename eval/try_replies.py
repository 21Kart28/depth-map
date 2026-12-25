"""Three ways to ask for the reflection, on answers that no score is made from."""

import json
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from real_run import real_provider, real_settings
from run_themes import copied_share, faults

import depthmap.analysis as analysis
import depthmap.prompts.analysis as prompts
from depthmap.codebook import load_codebook
from depthmap.validator import load_rules

BASE = prompts.SYSTEM_PROMPT
START, END = BASE.index("reflection: 2 to 4"), BASE.index("follow_up_question:")
RULES = """Call them "you", never "the user" and never
"I". Keep clear who did what. Add nothing: no feeling, reason or meaning they did not write. Do not
explain, interpret, reassure, advise or praise. Do not swap a word they chose for a stronger or
more clinical one.
"""
SHORT = """\
reflection: 1 or 2 short sentences to the person who wrote the answer, saying what it comes down
to. Use at most half as many words as the answer, and fewer for a long one. Pick what matters most
in it and leave the rest out; do not retell it from start to end. """ + RULES
MOMENT = """\
reflection: 1 or 2 complete sentences to the person who wrote the answer, about half as long as
the answer and never more than 40 words. Pick the one moment that matters most and leave the rest
out; do not retell the answer from start to end. Keep the turn in that moment, such as a "but", a
"for once", or the gap between what they wanted and what they did. Call them "you", never "the
user" and never "I". Name only people, events and feelings the answer states, and leave a part out
when it is not clear who "he" or "she" is. Do not say what an event meant to them or that it
stayed with them unless they wrote that. Do not explain, interpret, reassure, advise or praise. Do
not swap a word they chose for a stronger or more clinical one.
"""
EXAMPLE = """\
For the answer "Dana was moving on Saturday and I had promised to carry boxes. I wrote that my back
was bad and watched a film, and I kept picking up my phone to see if she had replied." a good
reflection is "You told Dana your back was bad, but you kept checking whether she had replied."
"""
QUESTION = BASE[END:].replace(
    "do not ask for something the answer already says.",
    "do not ask for something the answer already says or assume something it does not say.",
)
assert BASE[END:] != QUESTION
WAYS = {
    "short": (SHORT, BASE[END:]),
    "moment": (MOMENT, QUESTION),
    "moment with example": (MOMENT + EXAMPLE, QUESTION),
}

data = json.loads(Path(__file__).with_name("retrieval.json").read_text(encoding="utf-8"))["dev"]
answers = []
for person in data.values():
    texts = [item["text"] for item in person]
    answers += [text for text in texts if len(text) > 110][2::4][:5]
    # three of them make one long answer
    answers += [" ".join(texts[i : i + 4]) for i in (10, 26)]

settings = real_settings()
provider, codebook, rules = real_provider(settings), load_codebook(), load_rules()
print(settings.model, len(answers), "answers")


def words(text):
    return len(re.findall(r"[\w']+", text))


rows = []
for way, (text, rest) in WAYS.items():
    prompts.SYSTEM_PROMPT = BASE[:START] + text + rest

    def go(answer):
        try:
            question = "What stayed with you this week?"
            out = analysis.analyze(question, answer, provider, codebook, rules)
        except Exception as error:
            return answer, None, repr(error)[:200], []
        return answer, out.reflection, out.follow_up_question, out.themes

    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(go, answers))
    ok = [f for f in found if f[1]]
    share = statistics.median(words(f[1]) / words(f[0]) for f in ok)
    copies = sum(copied_share(f[0], f[1]) >= 0.8 for f in ok)
    other = sum(bool(set(faults(*f[:3])) - {"copies the answer"}) for f in ok)
    print(f"{way}: {len(ok)} replies, {copies} copies, {other} other faults, length {share:.2f}")
    rows += [{"way": way, "answer": f[0], "reflection": f[1], "question": f[2]} for f in found]
out = Path(__file__).with_name("results") / "try-replies-2.json"
out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
