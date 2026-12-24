"""The scores docs/EVALS.md gives. A change that moves one, up or down, has to change it here too."""

import json

import numpy as np
import pytest
from real_run import RESULTS, prompt_label
from run_retrieval import CASES, WORDS, look_up, pick_threshold, recall, reciprocal_rank, shown

from depthmap.ask import ASK_PROMPT, ASK_PROMPT_VERSION
from depthmap.codebook import load_codebook
from depthmap.config import Settings
from depthmap.prompts.analysis import ANALYSIS_PROMPT_VERSION, build_system_prompt
from depthmap.safety.classifier import RISK_PROMPT, RISK_PROMPT_VERSION


def test_lookup_by_shared_words():
    # the development people only: the held-out ones are scored once, not on every push
    lookups = look_up(json.loads(CASES.read_text(encoding="utf-8"))["dev"])
    some = [lookup for lookup in lookups if lookup.relevant]
    recalls = [recall(shown(lookup, WORDS), lookup.relevant) for lookup in some]
    ranks = [reciprocal_rank(shown(lookup, WORDS), lookup.relevant) for lookup in some]
    assert len(some) == 47
    assert round(float(np.mean(recalls)), 2) == 0.48
    assert round(float(np.mean(ranks)), 2) == 0.51
    assert pick_threshold(lookups, WORDS) == Settings(_env_file=None).retrieval_threshold


@pytest.mark.parametrize(
    "name, label",
    [
        (
            "themes",
            prompt_label("analysis", ANALYSIS_PROMPT_VERSION, build_system_prompt(load_codebook())),
        ),
        ("safety", prompt_label("risk check", RISK_PROMPT_VERSION, RISK_PROMPT)),
        ("ask", prompt_label("ask", ASK_PROMPT_VERSION, ASK_PROMPT)),
    ],
    ids=["themes", "safety", "ask"],
)
def test_the_newest_scores_are_for_the_prompt_in_the_code(name, label):
    # the build machine has no model to score with, so it checks that someone did: after
    # changing a prompt, run the eval again and commit the file it saves
    newest = max(RESULTS.glob(f"{name}-*.md"), key=lambda path: path.stem[-15:])
    assert label in newest.read_text(encoding="utf-8")
