import hashlib
import re
from typing import Protocol

import httpx

from depthmap.providers.base import ProviderError

# both services take {model, input} and reply with data[].embedding and data[].index
ENDPOINTS = {
    "openai": ("https://api.openai.com/v1/embeddings", "text-embedding-3-small"),
    "voyage": ("https://api.voyageai.com/v1/embeddings", "voyage-4-lite"),
}


class EmbeddingProvider(Protocol):
    """What retrieval needs from an embedding backend: one vector per text, in the same order."""

    # stored with each vector, and only vectors with the same name are compared, so anything
    # that changes the numbers has to change the name
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeEmbeddingProvider:
    """Offline stand-in that counts words into a fixed number of slots.

    Texts that share words get vectors that point the same way. It knows nothing about meaning,
    so "sad" and "unhappy" are as far apart as any two other words.
    """

    def __init__(self, dimension: int = 64):
        self.dimension = dimension
        self.name = f"fake:hash-{dimension}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in re.findall(r"[\w']+", text.lower()):
            # hashlib and not hash(): hash() of a string changes each time Python starts
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4]) % self.dimension] += 1.0
        return vector


class HTTPEmbeddingProvider:
    """Calls a hosted embeddings endpoint. Entry text leaves the machine when this is used."""

    def __init__(
        self,
        service: str,
        api_key: str,
        model: str | None = None,
        timeout: float = 30.0,
        client: httpx.Client | None = None,
    ):
        self.url, default_model = ENDPOINTS[service]
        self.model = model or default_model
        self.name = f"{service}:{self.model}"
        self._api_key = api_key
        self._timeout = timeout
        self._client = client

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self._client is None:
            self._client = httpx.Client(timeout=self._timeout)
        try:
            reply = self._client.post(
                self.url,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"model": self.model, "input": texts},
            )
            reply.raise_for_status()
            items = reply.json()["data"]
            # the services may return the vectors in any order; index says which text each is for
            vectors = [item["embedding"] for item in sorted(items, key=lambda item: item["index"])]
        except httpx.HTTPStatusError as error:
            # the status only: an error body can repeat the text that was sent
            raise ProviderError(
                f"embedding provider failed: HTTP {error.response.status_code}"
            ) from error
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            raise ProviderError(f"embedding provider failed: {type(error).__name__}") from error
        if len(vectors) != len(texts):
            raise ProviderError("embedding provider returned the wrong number of vectors")
        return vectors
