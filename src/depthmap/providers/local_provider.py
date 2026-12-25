import httpx
from pydantic import BaseModel

from depthmap.providers.base import ProviderError, Reply, UnusableReply


class LocalProvider:
    """Calls an open model on this machine, so an answer never leaves it.

    llama.cpp, Ollama and vLLM all serve the chat format used here.
    """

    name = "local"

    def __init__(self, url: str, model: str, timeout: float = 60.0):
        self.model = model
        self._url = f"{url}/v1/chat/completions"
        # without trust_env=False a proxy set on this machine would be sent every answer
        self._client = httpx.Client(timeout=timeout, trust_env=False)

    def complete_json(self, system: str, user: str, schema: type[BaseModel]) -> Reply:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            # the server lets the model write only what fits the schema
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            },
            # the likeliest word each time, so the same prompt gets the same reply
            "temperature": 0,
            # a small model can repeat itself without end, and this stops it
            "max_tokens": 2000,
        }
        try:
            reply = self._client.post(self._url, json=body)
            reply.raise_for_status()
            data = reply.json()
            choice, usage = data["choices"][0], data["usage"]
            tokens = (int(usage["prompt_tokens"]), int(usage["completion_tokens"]))
            text, ending = str(choice["message"]["content"] or ""), choice["finish_reason"]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            # the type only: an error body can repeat the text that was sent
            raise ProviderError(f"provider failed: {type(error).__name__}") from error
        if ending == "length":
            raise UnusableReply("provider reply was cut off", *tokens)
        if not text:
            raise UnusableReply("provider returned no text", *tokens)
        return Reply(text, *tokens)
