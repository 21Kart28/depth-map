import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from time import sleep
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


MESSAGE = {
    "id": "m",
    "type": "message",
    "role": "assistant",
    "model": "test-model",
    "content": [{"type": "text", "text": "{}"}],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 30, "output_tokens": 5},
}


@pytest.fixture
def call_server(monkeypatch):
    monkeypatch.setattr("depthmap.providers.anthropic_provider.time.sleep", lambda seconds: None)

    def call(*replies, **options):
        """Send one prompt to a server with these replies, and count what it got."""
        waiting = list(replies)

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["content-length"]))
                status, kind, body = waiting.pop(0)
                if status is None:
                    sleep(1)
                    return
                self.send_response(status)
                self.send_header("content-type", kind)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
            provider = AnthropicProvider("test-model", api_key="test-key", **options)
            try:
                result = provider.complete_json("s", "u", AnalysisOutput)
            except ProviderError as error:
                result = error
            server.shutdown()
        return result, len(replies) - len(waiting)

    return call


def failure(status):
    return status, "application/json", b'{"type": "error"}'


@pytest.mark.parametrize("status", [429, 500, 529])
def test_a_busy_model_is_asked_once_more(call_server, status):
    good = (200, "application/json", json.dumps(MESSAGE).encode())
    assert call_server(failure(status), good) == (Reply("{}", 30, 5), 2)
    result, calls = call_server(*[failure(status)] * 3)
    assert isinstance(result, ProviderError)
    assert calls == 2


@pytest.mark.parametrize("reply", [failure(400), failure(401), (None, "", b"")])
def test_a_refused_key_or_a_timeout_is_not_sent_again(call_server, reply):
    result, calls = call_server(reply, reply, timeout=0.3)
    assert isinstance(result, ProviderError)
    assert calls == 1


@pytest.mark.parametrize(
    "kind, body",
    [
        ("text/html", b"<html>secret</html>"),
        ("application/json", b""),
        ("application/json", b'{"content": "secret'),
        ("application/json", b"{}"),
    ],
)
def test_a_reply_that_is_no_message_is_a_provider_error(call_server, kind, body):
    result, _ = call_server((200, kind, body))
    assert isinstance(result, ProviderError)
    assert "secret" not in str(result)
