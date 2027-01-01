"""The client of the model server: what it accepts, and what counts as "the model is down"."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import numpy as np
import pytest

from rag.embed.inputs import DIMENSIONS
from rag.embed.inputs import MODEL as EMBED_MODEL
from rag.embed.inputs import REVISION as EMBED_REVISION
from rag.models.remote import InputRefused, ModelError, RemoteEmbedder, RemoteReranker, connect
from rag.rerank.inputs import MODEL as RERANK_MODEL
from rag.rerank.inputs import REVISION as RERANK_REVISION

EMBED = f"{EMBED_MODEL}@{EMBED_REVISION}"
RERANK = f"{RERANK_MODEL}@{RERANK_REVISION}"
VECTOR = [3.0, 4.0] + [0.0] * (DIMENSIONS - 2)

type Handler = Callable[[httpx.Request], httpx.Response]


def client(handler: Handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://127.0.0.1:1")


def says(body: Any, status: int = 200) -> Handler:
    # httpx refuses to write NaN; a broken server would not.
    return lambda _: httpx.Response(status, content=json.dumps(body))


def test_a_vector_comes_back_with_length_one() -> None:
    vector = RemoteEmbedder(client(says({"model": EMBED, "vector": VECTOR}))).embed("§ 19 für?")
    assert vector.dtype == np.float32
    assert vector[:2] == pytest.approx([0.6, 0.8])


def test_scores_come_back_in_the_order_of_the_texts() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.content)
        assert asked["question"] == "Frage ü"
        return httpx.Response(
            200, json={"model": RERANK, "scores": [float(len(t)) for t in asked["texts"]]}
        )

    assert RemoteReranker(client(handler)).score("Frage ü", ["aaa", "b"]) == [3.0, 1.0]


def test_no_texts_need_no_model() -> None:
    def never(_: httpx.Request) -> httpx.Response:
        raise AssertionError("asked")

    assert RemoteReranker(client(never)).score("Frage", []) == []


@pytest.mark.parametrize(
    "handler",
    [
        says({"model": f"{EMBED_MODEL}@other", "vector": VECTOR}),
        says({"model": EMBED, "vector": VECTOR[:-1]}),
        says({"model": EMBED, "vector": [float("nan"), *VECTOR[1:]]}),
        says({"model": EMBED, "vector": [0.0] * DIMENSIONS}),
        says({"model": EMBED, "vector": "text"}),
        says({"model": EMBED}),
        says(["not", "an", "object"]),
        says({"error": "no memory"}, 500),
        lambda _: httpx.Response(200, content=b"<html>"),
    ],
)
def test_a_wrong_vector_means_the_model_is_down(handler: Handler) -> None:
    with pytest.raises(ModelError) as raised:
        RemoteEmbedder(client(handler)).embed("Frage")
    assert not isinstance(raised.value, InputRefused)


@pytest.mark.parametrize(
    "scores", [[1.0], [1.0, float("inf")], [1.0, None], "ab", None, [1.0, 2.0, 3.0]]
)
def test_wrong_scores_mean_the_model_is_down(scores: Any) -> None:
    with pytest.raises(ModelError):
        RemoteReranker(client(says({"model": RERANK, "scores": scores}))).score("F", ["a", "b"])


@pytest.mark.parametrize(
    "error", [httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError]
)
def test_no_answer_means_the_model_is_down(error: type[httpx.TransportError]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error("gone", request=request)

    embedder = RemoteEmbedder(client(handler))
    with pytest.raises(ModelError):
        embedder.embed("Frage")
    assert not embedder.ready()


def test_a_refused_text_is_not_a_model_that_is_down() -> None:
    refuses = client(says({"error": "9000 tokens, at most 8192"}, 413))
    with pytest.raises(InputRefused):
        RemoteEmbedder(refuses).embed("lang")
    with pytest.raises(InputRefused):
        RemoteReranker(refuses).score("lang", ["a"])


def test_ready_asks_for_the_exact_model() -> None:
    only_one = client(says({"models": [EMBED], "device": "a card"}))
    assert RemoteEmbedder(only_one).ready()
    assert not RemoteReranker(only_one).ready()
    assert not RemoteEmbedder(client(says({"models": None}))).ready()


def test_an_error_never_repeats_the_question() -> None:
    echo = client(says({"error": "cannot read: Herr Müller schuldet"}, 500))
    with pytest.raises(ModelError) as raised:
        RemoteEmbedder(echo).embed("Herr Müller schuldet")
    assert "Müller" not in str(raised.value)


def test_the_connection_gives_up() -> None:
    with connect("http://127.0.0.1:8077") as made:
        assert made.timeout.connect == 2.0
        assert made.timeout.read is not None
