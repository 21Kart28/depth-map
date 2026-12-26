import json
import re

from pydantic import BaseModel

from depthmap.codebook import load_codebook
from depthmap.providers.base import Reply

# words in theme ids that say nothing about a topic: with them "I went back" was two themes
NO_TOPIC = {
    *("after", "back", "from", "self", "well"),
    *("dropped", "getting", "holding", "need", "putting", "stay", "went"),
}


class FakeProvider:
    """Offline stand-in that builds a reply from the answer text."""

    name = "fake"
    model = "keywords"

    def __init__(self):
        self._code_ids = load_codebook().active_ids()

    def _ask(self, user: str) -> dict:
        listed, question = user.rsplit("Question:", 1)
        words = set(re.findall(r"[a-z']{4,}", question.lower()))
        lines = re.findall(r"^id (\S+), (.*)$", listed, re.MULTILINE)
        return {
            "answer": "The offline provider only looks for shared words. It read nothing.",
            "entry_ids": [
                entry_id
                for entry_id, text in lines
                if words & set(re.findall(r"[a-z']{4,}", text.lower()))
            ],
        }

    def complete_json(self, system: str, user: str, schema: type[BaseModel]) -> Reply:
        # the risk classifier shares this provider; offline it finds nothing, so the phrase
        # lists are the only thing that can flag an entry
        if getattr(schema, "__name__", "") == "RiskClassification":
            return Reply(json.dumps({"categories": [], "passages": []}))
        if getattr(schema, "__name__", "") == "AskOutput":
            return Reply(json.dumps(self._ask(user)))

        answer = user.rsplit("Answer:", 1)[-1].strip()
        words = set(re.findall(r"[a-z']{4,}", answer.lower())) - NO_TOPIC
        # a code is picked when one of the longer words in its id is in the answer
        themes = [code_id for code_id in self._code_ids if words & set(code_id.split("-"))][:4]
        analysis = {
            "themes": themes,
            "candidate_themes": [],
            "theme_confidence": [{"theme": theme, "confidence": "low"} for theme in themes],
            "tone": {"valence": 0.0, "arousal": 0.0, "labels": []},
            "relational_episode": None,
            "change_talk": None,
            "sustain_talk": None,
            # the answer is not quoted back: the wording rules cannot tell a quote from the
            # model's own words, so "I felt depressed" in an answer would get the entry refused
            "reflection": (
                "This copy runs without a language model, so it has no reflection on your answer. "
                "The themes below, if any, are keyword matches."
            ),
            "follow_up_question": "What happened right after that?",
        }
        return Reply(json.dumps(analysis))
