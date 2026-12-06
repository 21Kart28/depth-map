import hashlib
import re
from typing import Protocol


class EmbeddingProvider(Protocol):
    """What retrieval needs from an embedding backend: one vector per text, in the same order."""

    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeEmbeddingProvider:
    """Offline stand-in that counts words into a fixed number of slots.

    Texts that share words get vectors that point the same way. It knows nothing about meaning,
    so "sad" and "unhappy" are as far apart as any two other words.
    """

    name = "fake"

    def __init__(self, dimension: int = 64):
        self.dimension = dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in re.findall(r"[\w']+", text.lower()):
            # hashlib and not hash(): hash() of a string changes each time Python starts
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4]) % self.dimension] += 1.0
        return vector
