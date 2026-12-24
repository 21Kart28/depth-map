import hashlib
import re
from pathlib import Path
from typing import Protocol

import httpx
import numpy as np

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


class LocalEmbeddingProvider:
    """Runs a small sentence model on this machine, so entry text never leaves it."""

    name = "local:all-MiniLM-L6-v2-quint8"

    def __init__(self, folder: Path):
        # imported here because they are an optional install, and only this class needs them
        from onnxruntime import InferenceSession, SessionOptions
        from tokenizers import Tokenizer, Truncation

        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        # the model was made for texts of up to 256 word pieces, so a longer answer is
        # compared by its beginning
        tokenizer.truncation = Truncation(max_length=256)
        tokenizer.padding = None
        self._tokenizer = tokenizer.compile()
        options = SessionOptions()
        # more threads than the small host has cores would only take memory
        options.intra_op_num_threads = 1
        self._model = InferenceSession(
            str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        ids = np.array([self._tokenizer.encode(text).ids], dtype=np.int64)
        inputs = {
            "input_ids": ids,
            "attention_mask": np.ones_like(ids),
            "token_type_ids": np.zeros_like(ids),
        }
        # one vector comes back per word piece, and their average stands for the whole text
        (pieces,) = self._model.run(None, inputs)
        return pieces[0].mean(axis=0).tolist()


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
