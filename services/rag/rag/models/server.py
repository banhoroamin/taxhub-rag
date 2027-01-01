# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = [
#     "huggingface-hub",
#     "numpy",
#     "sentence-transformers==6.3.0",
#     "torch==2.16.0",
# ]
#
# # On Windows, PyPI's PyTorch cannot use the graphics card; PyTorch's own index has one that can.
# [tool.uv.sources]
# torch = [{ index = "pytorch", marker = "sys_platform == 'win32'" }]
#
# [[tool.uv.index]]
# name = "pytorch"
# url = "https://download.pytorch.org/whl/cu132"
# explicit = true
# ///
"""Both models of the search, kept loaded, answering one question at a time.

This file runs alone on the compute machine (``uv run --script server.py``), with the dependencies
listed above. It must not import anything from ``rag``. The workers next to it load a model, compute
a batch and end; here somebody is waiting, and loading takes far longer than the answer.

- ``POST /embed`` ``{"text"}`` gives ``{"model", "vector"}``
- ``POST /score`` ``{"question", "texts"}`` gives ``{"model", "scores"}``
- ``GET /health`` gives ``{"models", "device", "most_memory_mib"}``

Two things keep it from being a door into the machine. It listens on ``127.0.0.1``, which only
programs on the same machine can reach: the service comes in through an SSH tunnel. And it ends when
its input closes, which happens when that connection does, so no forgotten server holds the card.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import traceback
from collections.abc import Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import IO, Any, Protocol

EMBED_MODEL = "BAAI/bge-m3"
EMBED_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
RERANK_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
"""The same as in ``rag/embed/inputs.py`` and ``rag/rerank/inputs.py``; a test compares them."""
MAX_TOKENS = 8192
BATCH_SIZE = 8
BATCH_TOKENS = 8192
"""Texts read together are all stretched to the longest of them. The longest section
has 15,662 characters: in a group of eight the card reads eight times that, mostly padding. Without
this limit the slow questions took half as long again (eval/reports/2027-01-01-service.md)."""
PORT = 8077
LARGEST_BODY = 8_000_000
"""Bytes. Thirty of the longest passages are about half a million."""

UNUSED_FILES = ["onnx/*", "imgs/*", "assets/*", "*.jpg", "colbert_linear.pt", "sparse_linear.pt"]


class TooLong(ValueError):
    """The model would ignore everything after its limit without a word. Say so instead."""


class Engine(Protocol):
    device: str

    def most_memory(self) -> int:
        """The most the models ever took on the card, in MiB, whatever else runs there."""
        ...

    def embed(self, text: str) -> list[float]: ...

    def score(self, question: str, texts: Sequence[str]) -> list[float]: ...


def check_lengths(tokens: Sequence[int]) -> None:
    if (longest := max(tokens, default=0)) > MAX_TOKENS:
        raise TooLong(f"{longest} tokens, at most {MAX_TOKENS}")


def groups(lengths: Sequence[int]) -> list[list[int]]:
    """Which texts to read together, shortest first: at most ``BATCH_SIZE``, and no more than
    ``BATCH_TOKENS`` once stretched. A longer text goes alone."""
    made: list[list[int]] = []
    for i in sorted(range(len(lengths)), key=lambda i: lengths[i]):
        # Sorted, so this text is the longest of the group it joins.
        if made and len(made[-1]) < BATCH_SIZE and (len(made[-1]) + 1) * lengths[i] <= BATCH_TOKENS:
            made[-1].append(i)
        else:
            made.append([i])
    return made


class Models:
    """The real ones, loaded the way the workers do."""

    def __init__(self) -> None:
        import torch
        from huggingface_hub import snapshot_download
        from sentence_transformers import CrossEncoder, SentenceTransformer

        card = torch.cuda.is_available()
        self._most_memory = torch.cuda.max_memory_reserved if card else lambda: 0
        self.device = torch.cuda.get_device_name() if card else "CPU"
        where: dict[str, Any] = {
            "device": "cuda" if card else "cpu",
            "model_kwargs": {"dtype": torch.float16 if card else torch.float32},
        }

        def files(model: str, revision: str) -> str:
            folder: str = snapshot_download(model, revision=revision, ignore_patterns=UNUSED_FILES)
            return folder

        self._embedder = SentenceTransformer(files(EMBED_MODEL, EMBED_REVISION), **where)
        self._embedder.max_seq_length = MAX_TOKENS
        self._reranker = CrossEncoder(
            files(RERANK_MODEL, RERANK_REVISION),
            max_length=MAX_TOKENS,
            activation_fn=torch.nn.Identity(),  # raw scores (ADR 0015)
            **where,
        )
        # The first run also prepares the card. Nobody should wait for that.
        self.embed("warm")
        self.score("warm", ["up"])

    def most_memory(self) -> int:
        return int(self._most_memory()) // 2**20

    def embed(self, text: str) -> list[float]:
        check_lengths([len(self._embedder.tokenizer(text, truncation=False)["input_ids"])])
        vector = self._embedder.encode([text], normalize_embeddings=True, convert_to_numpy=True)[0]
        return [float(n) for n in vector]

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        pairs = [(question, text) for text in texts]
        tokenize = self._reranker.tokenizer
        lengths = [len(tokenize(q, t, truncation=False)["input_ids"]) for q, t in pairs]
        check_lengths(lengths)
        scores = [0.0] * len(pairs)
        for group in groups(lengths):
            read = self._reranker.predict(
                [pairs[i] for i in group], batch_size=len(group), show_progress_bar=False
            )
            for i, score in zip(group, read, strict=True):
                scores[i] = float(score)
        return scores


class _Handler(BaseHTTPRequestHandler):
    engine: Engine
    card: threading.Lock
    protocol_version = "HTTP/1.1"  # keeps the connection open from one question to the next
    disable_nagle_algorithm = True  # send small answers at once

    def do_GET(self) -> None:
        if self.path != "/health":
            return self._answer(404, {"error": "unknown path"})
        models = [f"{EMBED_MODEL}@{EMBED_REVISION}", f"{RERANK_MODEL}@{RERANK_REVISION}"]
        answer = {
            "models": models,
            "device": self.engine.device,
            "most_memory_mib": self.engine.most_memory(),
        }
        self._answer(200, answer)

    def do_POST(self) -> None:
        size = int(self.headers.get("Content-Length") or 0)
        if size > LARGEST_BODY:
            self.close_connection = True  # the rest of the body is still on its way
            return self._answer(400, {"error": "body too large"})
        raw = self.rfile.read(size)
        run = {"/embed": self._embed, "/score": self._score}.get(self.path)
        if run is None:
            return self._answer(404, {"error": "unknown path"})
        try:
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise TypeError
            with self.card:
                answer = run(body)
            self._answer(200, answer)
        except TooLong as error:
            self._answer(413, {"error": str(error)})
        except (json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError):
            self._answer(400, {"error": "unexpected body"})
        except Exception as error:
            # Where it happened, without the message: it could repeat the question.
            traceback.print_tb(error.__traceback__)
            print(type(error).__name__, file=sys.stderr, flush=True)
            self._answer(500, {"error": type(error).__name__})

    def _embed(self, body: dict[str, Any]) -> dict[str, Any]:
        vector = self.engine.embed(_text(body["text"]))
        return {"model": f"{EMBED_MODEL}@{EMBED_REVISION}", "vector": vector}

    def _score(self, body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body["texts"], list):
            raise TypeError
        texts = [_text(text) for text in body["texts"]]
        scores = self.engine.score(_text(body["question"]), texts)
        return {"model": f"{RERANK_MODEL}@{RERANK_REVISION}", "scores": scores}

    def _answer(self, status: int, body: dict[str, Any]) -> None:
        content = json.dumps(body, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: Any) -> None:
        """No line per question."""


def _text(raw: Any) -> str:
    if not isinstance(raw, str):
        raise TypeError
    return raw


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64  # connections waiting to be accepted; the default of 5 refuses a burst
    # On Windows this option lets a second server take a port that is in use, without an error.
    allow_reuse_address = os.name != "nt"


def build(engine: Engine, port: int = PORT) -> ThreadingHTTPServer:
    """Ready to serve. Two questions may arrive together, the card takes one after the other."""
    handler = type("Handler", (_Handler,), {"engine": engine, "card": threading.Lock()})
    return _Server(("127.0.0.1", port), handler)


def stop_with(source: IO[bytes], server: ThreadingHTTPServer) -> None:
    """Stop ``server`` when ``source`` ends: nobody holds the other end any more."""

    def wait() -> None:
        while source.read(1):
            pass
        server.shutdown()

    threading.Thread(target=wait, daemon=True).start()


def main() -> None:
    print("loading both models", flush=True)
    engine = Models()
    with build(engine) as server:
        stop_with(sys.stdin.buffer, server)
        print(f"ready on port {PORT}, {engine.device}", flush=True)
        server.serve_forever()
    print("stopped", flush=True)


if __name__ == "__main__":
    main()
