"""What each provider is sent, and what counts as an answer. A small HTTP server plays them all."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, cast

import pytest

from rag.models.pause import PAUSE, Paused
from rag.models.remote import InputRefused, ModelError, StillLoading
from rag.models.writer import (
    CONTEXT,
    AnthropicWriter,
    LoadedFirst,
    OllamaWriter,
    OpenAIWriter,
    Reply,
    Writer,
)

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


class Loading:
    """An Ollama that takes as long to load as a test wants."""

    name = "ollama/slow"

    def __init__(self) -> None:
        self.inside, self.asked, self.loads = False, 0, 0
        self.may_finish, self.finished = threading.Event(), threading.Event()
        self.fails = False

    def loaded(self) -> bool:
        return self.inside

    def load(self) -> None:
        self.loads += 1
        assert self.may_finish.wait(5)
        try:
            if self.fails:
                raise ModelError("no such model")
            self.inside = True
        finally:
            self.finished.set()

    def complete(self, system: str, question: str, schema: dict[str, Any]) -> Reply:
        self.asked += 1
        return Reply({}, self.name, 0, 0)


def test_a_question_does_not_wait_for_a_model_that_is_still_loading() -> None:
    """Seen on 2027-01-02: loading took 115 s, a question gave up after 45, and Ollama then gave up
    loading too. The model never answered anything."""
    slow = Loading()
    writer = LoadedFirst(cast(OllamaWriter, slow))
    writer.start_loading()
    for _ in range(3):
        with pytest.raises(StillLoading):
            writer.complete("Regeln", SECRET, SCHEMA)
    assert not writer.ready()
    slow.may_finish.set()
    assert slow.finished.wait(5)
    assert writer.ready() and writer.complete("Regeln", "Frage", SCHEMA).model == slow.name
    assert (slow.loads, slow.asked) == (1, 1)


def test_loading_is_tried_again_after_it_failed() -> None:
    slow = Loading()
    slow.fails = True
    slow.may_finish.set()
    writer = LoadedFirst(cast(OllamaWriter, slow))
    for loads in (1, 2):
        slow.finished.clear()
        with pytest.raises(StillLoading):
            writer.complete("Regeln", "Frage", SCHEMA)
        assert slow.finished.wait(5)
        # The lock is given back a moment after the model said no.
        assert writer._lock.acquire(timeout=5)
        writer._lock.release()
        assert slow.loads == loads


def test_a_model_that_is_still_loading_is_not_left_alone_afterwards() -> None:
    now = 0.0
    paused = Paused("writer", lambda: now)

    def loading() -> str:
        raise StillLoading("soon")

    def broken() -> str:
        raise ModelError("down")

    assert paused.call(loading) is None
    assert paused.call(lambda: "answer") == "answer"
    assert paused.call(broken) is None
    assert paused.call(lambda: "answer") is None
    now = PAUSE + 1
    assert paused.call(lambda: "answer") == "answer"


def test_ollama_loads_with_the_context_it_will_be_asked_for(provider: Provider) -> None:
    writer = OllamaWriter(provider.url, MODEL)
    provider.says(ollama("", "load"))
    writer.load()
    provider.says(ollama("{}"))
    writer.complete("Regeln", "Frage", SCHEMA)
    (_, _, load), (_, _, ask) = provider.requests
    assert load["messages"] == [] and load["options"]["num_ctx"] == ask["options"]["num_ctx"]
    assert load["keep_alive"] == ask["keep_alive"]


def test_loaded_means_this_model_with_this_context(provider: Provider) -> None:
    writer = OllamaWriter(provider.url, MODEL)
    for models, loaded in (
        ([{"name": MODEL, "context_length": CONTEXT}], True),
        ([{"name": MODEL, "context_length": 2 * CONTEXT}], False),
        ([{"name": "another", "context_length": CONTEXT}], False),
        ([], False),
    ):
        provider.says({"models": models})
        assert writer.loaded() is loaded
    provider.says({"models": None})
    with pytest.raises(ModelError):
        writer.loaded()
    assert not LoadedFirst(writer).ready()
