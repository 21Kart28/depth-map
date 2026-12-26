from depthmap.config import Settings
from depthmap.providers.anthropic_provider import AnthropicProvider
from depthmap.providers.base import (
    LLMProvider,
    ProviderError,
    ProviderRefusal,
    Reply,
    UnusableReply,
)
from depthmap.providers.embeddings import (
    EmbeddingProvider,
    FakeEmbeddingProvider,
    LocalEmbeddingProvider,
)
from depthmap.providers.fake import FakeProvider
from depthmap.providers.local_provider import LocalProvider

__all__ = [
    "AnthropicProvider",
    "EmbeddingProvider",
    "FakeEmbeddingProvider",
    "FakeProvider",
    "LLMProvider",
    "LocalEmbeddingProvider",
    "LocalProvider",
    "ProviderError",
    "ProviderRefusal",
    "Reply",
    "UnusableReply",
    "get_embedding_provider",
    "get_provider",
]


def get_provider(settings: Settings) -> LLMProvider:
    if settings.provider == "fake":
        return FakeProvider()
    if settings.provider == "local":
        return LocalProvider(settings.local_url, settings.model, settings.timeout)
    key = settings.anthropic_api_key
    return AnthropicProvider(
        model=settings.model,
        api_key=key.get_secret_value() if key else None,
        timeout=settings.timeout,
    )


def get_embedding_provider(settings: Settings) -> EmbeddingProvider | None:
    service = settings.embedding_provider
    if service == "none":
        return None
    if service == "fake":
        return FakeEmbeddingProvider()
    folder = settings.embedding_folder
    if not (folder / "model.onnx").exists():
        raise ValueError(f"no model in {folder}: run python scripts/get_model.py")
    return LocalEmbeddingProvider(folder)
