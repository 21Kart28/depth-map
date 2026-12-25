from typing import NamedTuple, Protocol

from pydantic import BaseModel


class Reply(NamedTuple):
    """What a model wrote, and the tokens it read and wrote to get there."""

    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class ProviderError(Exception):
    # a reply that was refused or cut off is no use to anyone, but its tokens are still paid for
    def __init__(self, message: str, input_tokens: int = 0, output_tokens: int = 0):
        super().__init__(message)
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class UnusableReply(ProviderError):
    """The model was reached, but its reply is cut off or empty."""


class ProviderRefusal(ProviderError):
    def __init__(self, input_tokens: int = 0, output_tokens: int = 0):
        super().__init__("model refused to answer", input_tokens, output_tokens)


class LLMProvider(Protocol):
    """What analyze() needs from a model backend."""

    name: str
    model: str

    def complete_json(self, system: str, user: str, schema: type[BaseModel]) -> Reply: ...
