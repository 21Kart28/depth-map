import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from depthmap.models import AnalysisOutput
from depthmap.providers import LocalProvider, ProviderError, Reply, UnusableReply


@pytest.fixture
def server():
    """A stand-in for llama-server that sends back whatever the test sets."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["content-length"]))
            self.server.asked = (self.path, json.loads(body))
            self.send_response(self.server.status)
            self.end_headers()
            self.wfile.write(json.dumps(self.server.reply).encode())

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.status = 200
        server.reply = chat_reply('{"a": 1}')
        Thread(target=server.serve_forever, daemon=True).start()
        yield server
        server.shutdown()


def chat_reply(text, finish_reason="stop"):
    return {
        "choices": [{"message": {"content": text}, "finish_reason": finish_reason}],
        "usage": {"prompt_tokens": 30, "completion_tokens": 5},
    }


def ask(server):
    provider = LocalProvider(f"http://127.0.0.1:{server.server_port}", "test-model", timeout=5)
    return provider.complete_json("the system prompt", "the user text", AnalysisOutput)


def test_request_shape_and_returned_text(server):
    assert ask(server) == Reply('{"a": 1}', input_tokens=30, output_tokens=5)
    path, body = server.asked
    assert path == "/v1/chat/completions"
    assert [message["content"] for message in body["messages"]] == [
        "the system prompt",
        "the user text",
    ]
    schema = body["response_format"]["json_schema"]["schema"]
    assert "reflection" in schema["properties"]


def test_a_cut_off_reply_raises_with_its_tokens(server):
    server.reply = chat_reply('{"themes": [', finish_reason="length")
    with pytest.raises(UnusableReply, match="cut off") as raised:
        ask(server)
    assert raised.value.output_tokens == 5


NO_ENDING = {"choices": [{"message": {"content": "{}"}}], "usage": chat_reply("")["usage"]}
NO_COUNT = chat_reply("{}") | {"usage": {"prompt_tokens": None, "completion_tokens": None}}


@pytest.mark.parametrize("reply", [{}, {"choices": []}, [], chat_reply(""), NO_ENDING, NO_COUNT])
def test_a_reply_with_a_part_missing_raises(server, reply):
    server.reply = reply
    with pytest.raises(ProviderError):
        ask(server)


def test_a_proxy_on_the_machine_gets_nothing(server, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.delenv("NO_PROXY", raising=False)
    assert ask(server).text == '{"a": 1}'


def test_an_error_status_raises_without_the_body(server):
    server.status, server.reply = 500, {"error": "the user text"}
    with pytest.raises(ProviderError) as raised:
        ask(server)
    assert "the user text" not in str(raised.value)


def test_a_server_that_is_not_running_raises():
    with pytest.raises(ProviderError, match="ConnectError"):
        LocalProvider("http://127.0.0.1:9", "test-model", timeout=5).complete_json(
            "s", "u", AnalysisOutput
        )
