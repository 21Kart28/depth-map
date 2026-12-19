"""Finds the earlier entries closest to a new answer by comparing their vectors."""

import logging
from dataclasses import dataclass

import numpy as np

from depthmap.models import Entry

logger = logging.getLogger(__name__)


@dataclass
class Scored:
    entry: Entry
    score: float


def retrieve(
    query: list[float],
    candidates: list[tuple[Entry, list[float]]],
    k: int = 3,
    threshold: float = 0.3,
    exclude_id: str | None = None,
) -> list[Scored]:
    """The k candidates most like query by cosine similarity, best first.

    A candidate scoring under threshold is left out, and so is the entry with exclude_id.
    An empty list is a normal answer: a first entry has nothing to compare with, and an entry
    unlike every earlier one should get no context rather than the least bad match.
    """
    if k <= 0:
        return []
    query_vector = np.asarray(query, dtype=np.float32)
    query_length = np.linalg.norm(query_vector)
    # a vector of zeros points nowhere, so it has no angle to anything
    if query_vector.ndim != 1 or query_length == 0:
        return []

    kept = []
    for entry, vector in candidates:
        if entry.id == exclude_id:
            continue
        # a vector of another size came from another embedding model and cannot be compared
        if len(vector) != len(query_vector):
            logger.warning("entry %s has a vector of another size, skipped", entry.id)
            continue
        kept.append((entry, vector))
    if not kept:
        return []

    matrix = np.asarray([vector for _, vector in kept], dtype=np.float32)
    lengths = np.linalg.norm(matrix, axis=1)
    usable = lengths > 0
    # dividing each vector by its length first makes the dot product the cosine of the angle
    scores = np.full(len(kept), -np.inf, dtype=np.float32)
    scores[usable] = (matrix[usable] / lengths[usable, None]) @ (query_vector / query_length)

    # a stable sort keeps equal scores in the order they came in, which is newest first
    order = np.argsort(-scores, kind="stable")
    best = []
    for index in order[:k]:
        score = float(scores[index])
        if score < threshold:
            break
        # rounding in float32 can push the score of two identical vectors just past 1
        best.append(Scored(kept[index][0], min(score, 1.0)))
    return best
