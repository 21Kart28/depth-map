"""Finds the earlier entries closest to a new answer, by their vectors or by shared words."""

import math
import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

from depthmap.models import Entry


@dataclass
class Scored:
    entry: Entry
    score: float


def vector_scores(query: list[float], vectors: list[list[float]]) -> list[float]:
    """The cosine similarity of each vector to query, from -1 to 1."""
    if not vectors:
        return []
    matrix = np.asarray([query, *vectors], dtype=np.float32)
    lengths = np.linalg.norm(matrix, axis=1, keepdims=True)
    # a vector of zeros points nowhere, so it has no angle to anything and scores 0
    lengths[lengths == 0] = 1
    matrix /= lengths
    # with every length at 1 the dot product is the cosine of the angle
    return (matrix[1:] @ matrix[0]).tolist()


def word_scores(query: str, texts: list[str]) -> list[float]:
    """How many words each text shares with query, from 0 to 1, where rare words count more.

    This is the cosine similarity of TF-IDF weights, and rare means in few of these texts.
    """
    # phones type a curly apostrophe, which would cut "didn’t" into two words
    plain = [text.lower().replace("’", "'") for text in [query, *texts]]
    counts = [Counter(re.findall(r"[\w']+", text)) for text in plain]
    having = Counter(word for count in counts for word in count)
    # only the words a text has are kept: one long row per text with a place for every word
    # would let a few hundred odd answers fill the server's memory
    weights = [
        {
            word: math.log1p(times) * (1 + math.log((1 + len(counts)) / (1 + having[word])))
            for word, times in count.items()
        }
        for count in counts
    ]
    lengths = [math.hypot(*weight.values()) or 1 for weight in weights]
    mine = weights[0]
    return [
        sum(mine[word] * other[word] for word in mine.keys() & other.keys()) / (lengths[0] * length)
        for other, length in zip(weights[1:], lengths[1:], strict=True)
    ]


def best(entries: list[Entry], scores: list[float], k: int, threshold: float) -> list[Scored]:
    """The k entries with the highest scores, best first, without any under threshold.

    An empty list is a normal answer: a first entry has nothing to compare with.
    """
    # a stable sort keeps equal scores in the order they came in, which is newest first
    scored = [Scored(entry, score) for entry, score in zip(entries, scores, strict=True)]
    scored.sort(key=lambda item: -item.score)
    return [item for item in scored[:k] if item.score >= threshold]
