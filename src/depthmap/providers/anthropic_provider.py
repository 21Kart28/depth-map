import logging
import time

import anthropic
from pydantic import BaseModel

from depthmap.providers.base import ProviderError, ProviderRefusal, Reply, UnusableReply

# at DEBUG the SDK logs every request it sends, with the answer in it
logging.getLogger("anthropic").setLevel(logging.INFO)


class AnthropicProvider:
    """Calls the Messages API and asks for JSON in the shape of the schema."""

    name = "anthropic"

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        timeout: float = 60.0,
        client: anthropic.Anthropic | None = None,
    ):
        # the SDK would send a failed call twice more, also after a timeout, which triples the wait
        # and what it can cost. _send() repeats a call once, and only when the server says it failed
        self.max_retries = 0
        self.model = model
        self._api_key = api_key
        self._timeout = timeout
        self._client = client

    def complete_json(self, system: str, user: str, schema: type[BaseModel]) -> Reply:
        try:
            if self._client is None:
                self._client = anthropic.Anthropic(
                    api_key=self._api_key, timeout=self._timeout, max_retries=self.max_retries
                )
            # messages.parse() would validate the reply inside the SDK and drop the raw text
            # on failure, so the schema goes in output_config and analyze() validates
            message = self._send(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}
                },
            )
            return read(message)
        except anthropic.AnthropicError as error:
            raise ProviderError(f"provider failed: {error}") from error
        # a 200 that is no message, such as a web page from something in between
        except (AttributeError, TypeError, ValueError) as error:
            name = type(error).__name__
            raise ProviderError(f"provider sent something that is not a message: {name}") from error

    def _send(self, **request):
        try:
            return self._client.messages.create(**request)
        except anthropic.APIStatusError as error:
            if error.status_code != 429 and error.status_code < 500:
                raise
        time.sleep(1)
        return self._client.messages.create(**request)


def read(message) -> Reply:
    tokens = (message.usage.input_tokens, message.usage.output_tokens)
    # checked before the text: a refusal can come with text or with none
    if message.stop_reason == "refusal":
        raise ProviderRefusal(*tokens)
    # a reply that ran out of tokens is half a JSON object, and analyze() would only ask
    # again with the same limit, so it fails here with the real reason
    if message.stop_reason == "max_tokens":
        raise UnusableReply("provider reply was cut off", *tokens)
    # thinking blocks can come before the text block
    text = next((block.text for block in message.content if block.type == "text"), "")
    if not text:
        raise UnusableReply("provider returned no text", *tokens)
    return Reply(text, *tokens)
