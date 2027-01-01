"""The model server with invented models, asked by the real client over a real connection."""

from __future__ import annotations

import contextlib
import io
import os
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

from rag.compute import LOCAL, ComputeError
from rag.embed import inputs as embedding
from rag.models import __main__ as tunnel
from rag.models import server
from rag.models.remote import InputRefused, ModelError, RemoteEmbedder, RemoteReranker, connect
from rag.rerank import inputs as reranking


class Engine:
    device = "an invented card"

    def __init__(self) -> None:
        self.running = 0
        self.most = 0
        self.error: Exception | None = None

    def most_memory(self) -> int:
        return 2000

    def _run(self) -> None:
        self.running += 1
        self.most = max(self.most, self.running)
        time.sleep(0.01)
        self.running -= 1
        if self.error:
            raise self.error

    def embed(self, text: str) -> list[float]:
        self._run()
        return [float(len(text))] + [0.5] * (embedding.DIMENSIONS - 1)

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        self._run()
        return [float(len(question) - len(text)) for text in texts]


@pytest.fixture
def engine() -> Engine:
    return Engine()


@pytest.fixture
def client(engine: Engine) -> Iterator[httpx.Client]:
    running = server.build(engine, port=0)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    with connect(f"http://127.0.0.1:{running.server_address[1]}") as made:
        yield made
    running.shutdown()
    running.server_close()


def test_the_client_and_the_server_understand_each_other(client: httpx.Client) -> None:
    embedder, reranker = RemoteEmbedder(client), RemoteReranker(client)
    assert embedder.ready() and reranker.ready()
    assert client.get("/health").json()["most_memory_mib"] == 2000
    assert embedder.embed("§ 19 für")[0] > embedder.embed("§ 19 f")[0]  # "ü" is one character
    assert reranker.score("§§§", ["ä", "öü"]) == [2.0, 1.0]


def test_too_long_is_its_own_answer(client: httpx.Client, engine: Engine) -> None:
    engine.error = server.TooLong("9000 tokens, at most 8192")
    with pytest.raises(InputRefused):
        RemoteEmbedder(client).embed("lang")
    with pytest.raises(InputRefused):
        RemoteReranker(client).score("lang", ["a"])


def test_a_failure_is_an_answer_and_the_server_goes_on(
    client: httpx.Client, engine: Engine
) -> None:
    engine.error = RuntimeError("out of memory near 'Herr Müller'")
    answer = client.post("/embed", json={"text": "Herr Müller"})
    assert answer.status_code == 500 and "Müller" not in answer.text
    with pytest.raises(ModelError):
        RemoteEmbedder(client).embed("Frage")
    engine.error = None
    RemoteEmbedder(client).embed("Frage")


def test_a_number_that_is_not_one_is_a_failure(
    client: httpx.Client, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, "embed", lambda _: [float("nan")])
    assert client.post("/embed", json={"text": "a"}).status_code == 500


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("/embed", b"not json", 400),
        ("/embed", b"[]", 400),
        ("/embed", b'{"text": 3}', 400),
        ("/score", b'{"question": "a", "texts": "b"}', 400),
        ("/score", b'{"question": "a", "texts": [1]}', 400),
        ("/elsewhere", b"{}", 404),
    ],
)
def test_a_broken_request_is_refused(
    client: httpx.Client, path: str, body: bytes, status: int
) -> None:
    assert client.post(path, content=body).status_code == status
    assert client.get("/health").status_code == 200  # the same connection still works


def test_a_body_that_is_too_large_is_not_read(client: httpx.Client) -> None:
    body = b"a" * (server.LARGEST_BODY + 1)
    # The connection may close while the client is still sending.
    with contextlib.suppress(httpx.TransportError):
        assert client.post("/embed", content=body).status_code == 400
    assert client.get("/health").status_code == 200


def test_questions_that_arrive_together_wait_for_the_card(
    client: httpx.Client, engine: Engine
) -> None:
    def ask(_: int) -> int:
        return client.post("/embed", json={"text": "a"}).status_code

    with ThreadPoolExecutor(20) as pool:
        assert list(pool.map(ask, range(20))) == [200] * 20
    assert engine.most == 1


def test_only_its_own_machine_can_reach_it(engine: Engine) -> None:
    with server.build(engine, port=0) as running:
        assert running.server_address[0] == "127.0.0.1"


def test_it_stops_when_whoever_started_it_is_gone(engine: Engine) -> None:
    read, write = os.pipe()
    with server.build(engine, port=0) as running:
        server.stop_with(os.fdopen(read, "rb"), running)
        serving = threading.Thread(target=running.serve_forever)
        serving.start()
        os.write(write, b"still here")
        time.sleep(0.05)
        assert serving.is_alive()
        os.close(write)
        serving.join(timeout=5)
        assert not serving.is_alive()


def test_it_runs_the_models_of_the_stored_vectors_and_scores() -> None:
    assert (server.EMBED_MODEL, server.EMBED_REVISION) == (embedding.MODEL, embedding.REVISION)
    assert (server.RERANK_MODEL, server.RERANK_REVISION) == (reranking.MODEL, reranking.REVISION)
    assert server.MAX_TOKENS == embedding.MAX_TOKENS == reranking.MAX_TOKENS


def test_texts_over_the_limit_are_refused_by_length() -> None:
    server.check_lengths([3, server.MAX_TOKENS])
    with pytest.raises(server.TooLong):
        server.check_lengths([3, server.MAX_TOKENS + 1])


def test_a_long_text_does_not_stretch_the_short_ones() -> None:
    lengths = [300, 5000, 200, 400, 300]
    groups = server.groups(lengths)
    assert groups == [[2, 0, 4, 3], [1]]
    assert sorted(i for group in groups for i in group) == list(range(5))


def test_groups_stay_within_the_card() -> None:
    lengths = [(i * 377) % server.MAX_TOKENS + 1 for i in range(200)]
    for group in server.groups(lengths):
        assert 1 <= len(group) <= server.BATCH_SIZE
        longest = max(lengths[i] for i in group)
        assert len(group) == 1 or len(group) * longest <= server.BATCH_TOKENS
    assert server.groups([]) == []


def test_the_tunnel_ends_on_this_machine_only() -> None:
    command = tunnel.command("a-machine")
    forwards = [command[i + 1] for i, word in enumerate(command) if word == "-L"]
    assert forwards == ["127.0.0.1:8077:127.0.0.1:8077", "127.0.0.1:8078:127.0.0.1:11434"]
    assert "ExitOnForwardFailure=yes" in command
    assert command[command.index("a-machine") + 1 :][:3] == ["uv", "run", "--script"]


def test_on_this_machine_there_is_no_tunnel() -> None:
    command = tunnel.command(LOCAL)
    assert command[:3] == ["uv", "run", "--script"] and Path(command[3]).is_file()


def test_a_machine_that_cannot_be_reached_is_said_plainly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fails(step: str, command: list[str]) -> None:
        raise ComputeError(f"could not {step}: scp ended with code 255")

    monkeypatch.setenv("TAXHUB_COMPUTE_HOST", "a-machine")
    monkeypatch.setattr(tunnel, "run_step", fails)
    with pytest.raises(SystemExit, match="could not copy"):
        tunnel.main()
    monkeypatch.delenv("TAXHUB_COMPUTE_HOST")
    with pytest.raises(SystemExit, match="TAXHUB_COMPUTE_HOST"):
        tunnel.main()


def test_an_input_that_is_already_closed_stops_it_at_once(engine: Engine) -> None:
    with server.build(engine, port=0) as running:
        server.stop_with(io.BytesIO(b""), running)
        serving = threading.Thread(target=running.serve_forever)
        serving.start()
        serving.join(timeout=5)
        assert not serving.is_alive()
