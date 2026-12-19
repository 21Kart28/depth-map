"""Finds the earlier entries closest to a new answer by comparing their vectors."""

from dataclasses import dataclass

from depthmap.models import Entry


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
    No candidates, or none over the threshold, gives an empty list.
    """
    raise NotImplementedError
