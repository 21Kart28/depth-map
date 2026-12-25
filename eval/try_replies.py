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
WAYS = {
    "now": BASE[START:END],
    "short": """\
reflection: 1 or 2 short sentences to the person who wrote the answer, saying what it comes down
to. Use at most half as many words as the answer, and fewer for a long one. Pick what matters most
in it and leave the rest out; do not retell it from start to end. """ + RULES,
    "both sides": """\
reflection: 1 or 2 short sentences to the person who wrote the answer, at most half as long as the
answer. Do not retell it. If two things in it pull against each other, such as what they wanted and
what they did, or what they expected and what came, put those two next to each other. If not, give
the one point the rest hangs on. """ + RULES,
    "listener": """\
reflection: what a good listener would say back in 1 or 2 short sentences to show they understood,
at most half as long as the answer. A listener does not repeat the story: they say the point of it
in plain words, the way one says "so you wanted to go, and still said no". """ + RULES,
}

data = json.loads(Path(__file__).with_name("retrieval.json").read_text(encoding="utf-8"))["dev"]
answers = []
for person in data.values():
    texts = [item["text"] for item in person]
    answers += [text for text in texts if len(text) > 110][::4][:5]
    # three of them make one long answer
    answers += [" ".join(texts[i : i + 4]) for i in (3, 20)]

settings = real_settings()
provider, codebook, rules = real_provider(settings), load_codebook(), load_rules()
print(settings.model, len(answers), "answers")


def words(text):
    return len(re.findall(r"[\w']+", text))


rows = []
for way, text in WAYS.items():
    prompts.SYSTEM_PROMPT = BASE[:START] + text + BASE[END:]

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
out = Path(__file__).with_name("results") / "try-replies.json"
out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
