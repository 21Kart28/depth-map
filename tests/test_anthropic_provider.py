from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from anthropic.types import TextBlock, ThinkingBlock

from depthmap.models import AnalysisOutput
from depthmap.providers import (
    AnthropicProvider,
    ProviderError,
    ProviderRefusal,
    Reply,
    UnusableReply,
)


class StubMessages:
    def __init__(self, content=None, error=None, stop_reason="end_turn"):
        self.content = content
        self.error = error
        self.stop_reason = stop_reason
        self.request = None

    def create(self, **request):
        self.request = request
        if self.error:
            raise self.error
        usage = SimpleNamespace(input_tokens=30, output_tokens=5)
        return SimpleNamespace(content=self.content, stop_reason=self.stop_reason, usage=usage)


def make_provider(content=None, error=None, stop_reason="end_turn"):
    messages = StubMessages(content, error, stop_reason)
    provider = AnthropicProvider(model="test-model", client=SimpleNamespace(messages=messages))
    return provider, messages


def test_request_shape_and_returned_text():
    provider, messages = make_provider([TextBlock(type="text", text='{"a": 1}')])
    reply = provider.complete_json("the system prompt", "the user text", AnalysisOutput)
    assert reply == Reply('{"a": 1}', input_tokens=30, output_tokens=5)

    request = messages.request
    assert request["model"] == "test-model"
    assert request["system"] == "the system prompt"
    assert request["messages"] == [{"role": "user", "content": "the user text"}]
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert "reflection" in request["output_config"]["format"]["schema"]["properties"]
    assert "temperature" not in request


def test_text_is_found_after_a_thinking_block():
    thinking = ThinkingBlock(type="thinking", thinking="", signature="sig")
    provider, _ = make_provider([thinking, TextBlock(type="text", text="{}")])
    assert provider.complete_json("s", "u", AnalysisOutput).text == "{}"


def test_empty_content_raises():
    provider, _ = make_provider([])
    with pytest.raises(ProviderError):
        provider.complete_json("s", "u", AnalysisOutput)


def test_refusal_raises_its_own_error():
    for content in ([TextBlock(type="text", text="I can't help with that.")], []):
        provider, _ = make_provider(content, stop_reason="refusal")
        with pytest.raises(ProviderRefusal, match="model refused to answer"):
            provider.complete_json("s", "u", AnalysisOutput)


def test_cut_off_reply_raises():
    for content in ([TextBlock(type="text", text='{"themes": ["putting-off')], []):
        provider, _ = make_provider(content, stop_reason="max_tokens")
        with pytest.raises(UnusableReply, match="provider reply was cut off") as raised:
            provider.complete_json("s", "u", AnalysisOutput)
        assert raised.value.output_tokens == 5


def test_connection_error_is_wrapped():
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    provider, _ = make_provider(error=anthropic.APIConnectionError(request=request))
    with pytest.raises(ProviderError) as raised:
        provider.complete_json("s", "u", AnalysisOutput)
    assert isinstance(raised.value.__cause__, anthropic.APIConnectionError)


def test_a_debug_log_leaves_the_answer_out(monkeypatch, caplog):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    caplog.set_level("DEBUG")
    with pytest.raises(ProviderError):
        AnthropicProvider("test-model", api_key="test-key").complete_json(
            "s", "the user text", AnalysisOutput
        )
    assert "the user text" not in caplog.text


def test_a_failed_call_is_not_sent_again(monkeypatch):
    # DEPLOY.md promises at most 4 calls for one answer, and the SDK repeats failed ones unless
    # it is told not to
    calls = []

    class Overloaded(BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(self.path)
            self.rfile.read(int(self.headers["content-length"]))
            self.send_error(529)

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Overloaded) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
        with pytest.raises(ProviderError):
            AnthropicProvider("test-model", api_key="test-key").complete_json(
                "s", "u", AnalysisOutput
            )
        server.shutdown()
    assert calls == ["/v1/messages"]
