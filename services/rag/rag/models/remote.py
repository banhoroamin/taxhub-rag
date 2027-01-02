"""The two models the search needs, behind interfaces, and the client of the server that runs them.

The search only knows :class:`Embedder` and :class:`Reranker`: a question in, numbers out. Where
the model runs is decided when the service starts, so it can move to another machine, or a test can
put an invented one there, without changing the search.

Every answer says which model and which exact version wrote it. Vectors of two models cannot be
compared, yet comparing them gives no error, only a wrong order. So a server with another model
counts as one that is down.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any, Protocol

import httpx
import numpy as np

from rag.embed import inputs as embedding
from rag.embed.store import Vector
from rag.rerank import inputs as reranking

CONNECT_SECONDS = 2.0
EMBED_SECONDS = 5.0
SCORE_SECONDS = 10.0
"""Measured on the compute machine at the 95th percentile: 27 ms for a vector, 1.2 s for the scores
of 30 passages (eval/reports/2027-01-01-latency.md). More than that is for a first, cold run."""
TOO_LONG = 413
"""The status for a text over the model's limit."""


class ModelError(RuntimeError):
    """The model gave nothing usable. The message never holds the question."""


class StillLoading(ModelError):
    """Nothing is broken: the model is on its way into memory. Ask again later."""


class InputRefused(ModelError):
    """This text was refused, the model itself works: the next question may pass."""


class Embedder(Protocol):
    def embed(self, question: str) -> Vector:
        """The question's vector, of length 1. Raises :class:`ModelError`."""
        ...

    def ready(self) -> bool: ...


class Reranker(Protocol):
    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        """One score per text, in their order. Raises :class:`ModelError`."""
        ...

    def ready(self) -> bool: ...


def connect(url: str) -> httpx.Client:
    """One client for both models: it keeps the connection open between questions. Proxy settings of
    the machine are ignored, a question goes to ``url`` and nowhere else."""
    timeout = httpx.Timeout(SCORE_SECONDS, connect=CONNECT_SECONDS)
    return httpx.Client(base_url=url, timeout=timeout, trust_env=False)


class RemoteEmbedder:
    name = f"{embedding.MODEL}@{embedding.REVISION}"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def embed(self, question: str) -> Vector:
        answer = _post(self._client, "/embed", {"text": question}, self.name, EMBED_SECONDS)
        vector = np.array(_numbers(answer.get("vector"), embedding.DIMENSIONS), dtype=np.float32)
        length = float(np.linalg.norm(vector))
        if not length > 0:
            raise ModelError("the vector has no direction")
        unit: Vector = vector / np.float32(length)
        return unit

    def ready(self) -> bool:
        return _serves(self._client, self.name)


class RemoteReranker:
    name = f"{reranking.MODEL}@{reranking.REVISION}"

    def __init__(self, client: httpx.Client) -> None:
        self._client = client

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        body = {"question": question, "texts": list(texts)}
        answer = _post(self._client, "/score", body, self.name, SCORE_SECONDS)
        return _numbers(answer.get("scores"), len(texts))

    def ready(self) -> bool:
        return _serves(self._client, self.name)


def _post(
    client: httpx.Client, path: str, body: dict[str, Any], model: str, seconds: float
) -> dict[str, Any]:
    timeout = httpx.Timeout(seconds, connect=CONNECT_SECONDS)
    try:
        response = client.post(path, json=body, timeout=timeout)
        if response.status_code == TOO_LONG:
            raise InputRefused(f"{path}: the text is longer than the model reads")
        # The server's own words stay out: they might repeat the question.
        if response.status_code != 200:
            raise ModelError(f"{path}: status {response.status_code}")
        answer = response.json()
    except httpx.HTTPError as error:
        raise ModelError(f"{path}: no answer ({type(error).__name__})") from None
    except ValueError:
        raise ModelError(f"{path}: the answer is not JSON") from None
    if not isinstance(answer, dict) or answer.get("model") != model:
        raise ModelError(f"{path}: the answer is not from {model}")
    return answer


def _numbers(raw: Any, count: int) -> list[float]:
    if not isinstance(raw, list) or len(raw) != count:
        raise ModelError(f"expected a list of {count} numbers")
    if not all(isinstance(n, int | float) and math.isfinite(n) for n in raw):
        raise ModelError("a number is missing or not finite")
    return [float(n) for n in raw]


def _serves(client: httpx.Client, model: str) -> bool:
    try:
        response = client.get("/health", timeout=CONNECT_SECONDS)
        answer = response.json() if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return False
    served = answer.get("models") if isinstance(answer, dict) else None
    return isinstance(served, list) and model in served
