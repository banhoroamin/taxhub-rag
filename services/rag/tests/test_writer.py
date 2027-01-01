"""What each provider is sent, and what counts as an answer. A small HTTP server plays them all."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from rag.models.remote import InputRefused, ModelError
from rag.models.writer import CONTEXT, AnthropicWriter, OllamaWriter, OpenAIWriter, Writer

MODEL, KEY = "a-model", "a-secret-key"
SCHEMA = {"type": "object", "properties": {"covered": {"type": "boolean"}}}
DATA = {"covered": True, "text": "für § 19"}
SECRET = "Mandantin Mustermann fragt"


class Provider:
    """Answers every request with ``status`` and ``body``, and keeps what it was sent."""

    def __init__(self) -> None:
        self.status, self.body = 200, b"{}"
        self.requests: list[tuple[str, dict[str, str], Any]] = []
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self) -> None:
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                headers = {name.lower(): value for name, value in self.headers.items()}
                provider.requests.append((self.path, headers, json.loads(raw) if raw else None))
                self.send_response(provider.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(provider.body)))
                self.end_headers()
                self.wfile.write(provider.body)

            do_GET = do_POST = answer

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()

    def says(self, body: Any, status: int = 200) -> None:
        self.status = status
        self.body = body if isinstance(body, bytes) else json.dumps(body).encode()


@pytest.fixture
def provider() -> Iterator[Provider]:
    running = Provider()
    yield running
    running.server.shutdown()
    running.server.server_close()


def ollama(text: str, end: str = "stop") -> dict[str, Any]:
    return {
        "message": {"role": "assistant", "content": text},
        "done_reason": end,
        "prompt_eval_count": 7,
        "eval_count": 3,
    }


def openai(text: str | None, end: str = "stop") -> dict[str, Any]:
    return {
        "choices": [{"finish_reason": end, "message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 3},
    }


def claude(text: str, end: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [
            {"type": "thinking", "thinking": "", "signature": "x"},
            {"type": "text", "text": text},
        ],
        "stop_reason": end,
        "stop_sequence": None,
        "usage": {"input_tokens": 7, "output_tokens": 3},
    }


type Build = Callable[[str], Writer]
type Says = Callable[..., dict[str, Any]]
PROVIDERS: dict[str, tuple[Build, Says, str]] = {
    "ollama": (lambda url: OllamaWriter(url, MODEL), ollama, "length"),
    "openai": (lambda url: OpenAIWriter(f"{url}/v1", MODEL, KEY), openai, "length"),
    "anthropic": (lambda url: AnthropicWriter(MODEL, KEY, url), claude, "max_tokens"),
}
each = pytest.mark.parametrize("which", PROVIDERS)


@each
def test_a_complete_answer_is_an_object_and_names_its_model(provider: Provider, which: str) -> None:
    build, says, _ = PROVIDERS[which]
    provider.says(says(json.dumps(DATA)))
    reply = build(provider.url).complete("Regeln", "Frage ü?", SCHEMA)
    assert reply.data == DATA
    assert reply.model == f"{which}/{MODEL}"
    assert (reply.tokens_read, reply.tokens_written) == (7, 3)
    sent = json.dumps(provider.requests[0][2], ensure_ascii=False)
    assert "Regeln" in sent and "Frage ü?" in sent and json.dumps(SCHEMA) in sent


@each
def test_half_an_answer_is_none(provider: Provider, which: str) -> None:
    build, says, cut = PROVIDERS[which]
    provider.says(says(json.dumps(DATA), cut))
    with pytest.raises(ModelError, match="not complete"):
        build(provider.url).complete("Regeln", SECRET, SCHEMA)


@each
@pytest.mark.parametrize("text", ["Gern, hier ist die Antwort", '{"covered": tr', "[1]", ""])
def test_what_is_not_an_object_is_none(provider: Provider, which: str, text: str) -> None:
    build, says, _ = PROVIDERS[which]
    provider.says(says(text))
    with pytest.raises(ModelError) as raised:
        build(provider.url).complete("Regeln", SECRET, SCHEMA)
    assert not isinstance(raised.value, InputRefused)


@each
def test_an_error_repeats_neither_question_nor_key(provider: Provider, which: str) -> None:
    build, _, _ = PROVIDERS[which]
    for status in (400, 401, 404):
        provider.says({"error": {"message": f"bad: {SECRET} {KEY}"}}, status)
        with pytest.raises(ModelError) as raised:
            build(provider.url).complete("Regeln", SECRET, SCHEMA)
        assert str(status) in str(raised.value)
        assert "Mustermann" not in str(raised.value) and KEY not in str(raised.value)


@each
def test_nobody_there_is_a_model_error(which: str) -> None:
    writer = PROVIDERS[which][0]("http://127.0.0.1:9")
    with pytest.raises(ModelError):
        writer.complete("Regeln", "Frage", SCHEMA)
    assert not writer.ready()


@pytest.mark.parametrize(
    ("which", "body"),
    [
        ("ollama", {"error": "request (3623 tokens) exceeds the available context size (2048)"}),
        ("openai", {"error": {"code": "context_length_exceeded", "message": "too long"}}),
    ],
)
def test_a_text_that_is_too_long_is_told_apart(provider: Provider, which: str, body: Any) -> None:
    provider.says(body, 400)
    with pytest.raises(InputRefused):
        PROVIDERS[which][0](provider.url).complete("Regeln", "Frage", SCHEMA)


def test_a_text_that_leaves_no_room_to_write_is_too_long(provider: Provider) -> None:
    """Seen in the trial: a prompt of 8,000 tokens fits into 8,192, its answer does not."""
    provider.says({**ollama('{"cov', "length"), "prompt_eval_count": CONTEXT - 200})
    with pytest.raises(InputRefused):
        OllamaWriter(provider.url, MODEL).complete("Regeln", "Frage", SCHEMA)


def test_ollama_is_told_to_refuse_and_not_to_cut(provider: Provider) -> None:
    provider.says(ollama("{}"))
    OllamaWriter(provider.url, MODEL).complete("Regeln", "Frage", SCHEMA)
    path, _, sent = provider.requests[0]
    assert path == "/api/chat"
    assert sent["truncate"] is False
    assert sent["options"]["num_ctx"] and sent["options"]["temperature"] == 0


def test_a_hosted_model_gets_its_key_and_only_its_own_address(
    provider: Provider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:9")
    provider.says(claude("{}"))
    AnthropicWriter(MODEL, KEY, provider.url).complete("Regeln", "Frage", SCHEMA)
    provider.says(openai("{}"))
    OpenAIWriter(provider.url, MODEL, KEY).complete("Regeln", "Frage", SCHEMA)
    (path, headers, _), (path2, headers2, _) = provider.requests
    assert (path, headers["authorization"]) == ("/v1/messages", f"Bearer {KEY}")
    assert (path2, headers2["authorization"]) == ("/chat/completions", f"Bearer {KEY}")


def test_a_local_model_is_ready_only_if_it_is_installed(provider: Provider) -> None:
    provider.says({"models": [{"name": MODEL}]})
    assert OllamaWriter(provider.url, MODEL).ready()
    assert not OllamaWriter(provider.url, "another").ready()
    provider.says({}, 500)
    assert not OllamaWriter(provider.url, MODEL).ready()
