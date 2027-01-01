"""Today's ranking for a question nobody has asked before.

Until here every vector and score was computed beforehand. Now the models answer while somebody
waits, and sometimes they do not answer. So each answer says in which *mode* it was found:

- ``full``: BM25 and vectors fused, the best 30 reordered by the reranker (ADR 0014, 0015);
- ``hybrid``: the same without the reranker;
- ``bm25``: words alone, when the question has no vector or the vector store fails.

BM25 needs no model and no store, so there is always an answer.

A model that failed is left alone for ``PAUSE`` seconds (a *circuit breaker*). Without it, a machine
that is switched off would make every single question wait for the timeout. A text the model refuses
because it is too long does not start the pause: the model works, and the next question is another.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from rag.domain import VISIBLE_TO, DomainPack, PackError
from rag.embed.inputs import embedded_text, key
from rag.embed.store import StoreError, load_store
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.models.remote import Embedder, InputRefused, ModelError, Reranker
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.chroma import ChromaIndex
from rag.retrieval.dense import VectorSearch
from rag.retrieval.hybrid import HybridHit, HybridIndex, Leg, scores
from rag.retrieval.hybrid import citing as hybrid_citing
from rag.retrieval.rerank import DEPTH, RerankedHit, averaged, citing, rerank
from rag.retrieval.tokenizer import Tokenizer

log = logging.getLogger(__name__)

type Mode = Literal["full", "hybrid", "bm25"]

# The ranking Phase 2 kept, `header-header-averaged-cited`. A test compares it with the measured
# one on every golden question.
READING = "header"
FUSE = hybrid_citing(scores)
ORDER = citing(averaged)

PAUSE = 30.0
"""Seconds a model is left alone after it failed."""


@dataclass(frozen=True)
class Found:
    mode: Mode
    hits: list[RerankedHit]
    """At most ``DEPTH``, best first. In ``bm25`` mode nothing but the words speaks for them."""
    milliseconds: dict[str, float] = field(default_factory=dict)


class _Paused:
    """Calls a model unless it failed less than ``PAUSE`` seconds ago. ``None`` means no result."""

    def __init__(self, name: str, clock: Callable[[], float]) -> None:
        self._name, self._clock = name, clock
        self._until = float("-inf")

    def call[T](self, ask: Callable[[], T]) -> T | None:
        if self._clock() < self._until:
            return None
        try:
            return ask()
        except InputRefused as error:
            log.warning("%s refused one text: %s", self._name, error)
        except ModelError as error:
            self._until = self._clock() + PAUSE
            log.warning("%s is down, next try in %.0f s: %s", self._name, PAUSE, error)
        return None


class LiveSearch:
    def __init__(
        self,
        lexical: BM25Index,
        dense: VectorSearch | None,
        embedder: Embedder,
        reranker: Reranker,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """``dense`` is ``None`` when the vector store could not be opened."""
        self._lexical = lexical
        self._hybrid = HybridIndex(lexical, dense, FUSE) if dense is not None else None
        self._embedder, self._reranker = embedder, reranker
        self._embedding, self._reading = _Paused("embedder", clock), _Paused("reranker", clock)

    def search(self, question: str, audience: str) -> Found:
        """``audience`` comes from who is asking, never from the question (ADR 0006). Each index
        leaves hidden passages out before it ranks, in every mode, so none reaches a model."""
        visible = VISIBLE_TO[audience]
        watch = _Watch()
        hits = None
        if self._hybrid is not None:
            vector = self._embedding.call(lambda: self._embedder.embed(question))
            watch.lap("embed")
            if vector is not None:
                hits = self._fused(self._hybrid, question, vector, visible)
        if hits is None:
            words = self._lexical.search(question, visible, DEPTH)
            alone = [HybridHit(h.chunk, h.score, Leg(i, h), None) for i, h in enumerate(words, 1)]
            watch.lap("search")
            return Found("bm25", rerank(alone, None, ORDER), watch.laps)
        watch.lap("search")
        texts = [embedded_text(hit.chunk, READING) for hit in hits]
        read = self._reading.call(lambda: self._reranker.score(question, texts))
        watch.lap("rerank")
        return Found("hybrid" if read is None else "full", rerank(hits, read, ORDER), watch.laps)

    @staticmethod
    def _fused(
        index: HybridIndex, question: str, vector: NDArray[np.float32], visible: frozenset[str]
    ) -> list[HybridHit] | None:
        try:
            return index.search(question, vector, visible, DEPTH)
        except Exception as error:  # a store fails in its own ways; BM25 alone still answers
            log.error("the vector store failed: %s", type(error).__name__)
            return None

    def state(self) -> dict[str, bool]:
        """What works right now. Asks the models."""
        return {
            "vector_store": self._hybrid is not None,
            "embedder": self._embedder.ready(),
            "reranker": self._reranker.ready(),
        }


class _Watch:
    def __init__(self) -> None:
        self.laps: dict[str, float] = {}
        self._last = time.perf_counter()

    def lap(self, name: str) -> None:
        now = time.perf_counter()
        self.laps[name] = round((now - self._last) * 1000, 1)
        self._last = now


def load_search(
    pack: DomainPack,
    embedder: Embedder,
    reranker: Reranker,
    chroma_dir: Path,
    clock: Callable[[], float] = time.monotonic,
) -> LiveSearch:
    """Reads the corpus and opens the indexes. A corpus that cannot be read is an error; a vector
    store that cannot be opened is not, BM25 answers without it."""
    if pack.tokenizer is None:
        raise PackError(f"pack {pack.name} has no [tokenizer], which BM25 needs")
    chunks = chunk_corpus(read_corpus(pack), pack)
    lexical = BM25Index(chunks, Tokenizer(pack.tokenizer))
    dense: VectorSearch | None = None
    try:
        dense = ChromaIndex(chroma_dir, f"sections-{READING}", chunks, _vectors(pack, chunks))
    except Exception as error:  # see LiveSearch._fused
        log.error("no vector store, BM25 answers alone: %s", error)
    return LiveSearch(lexical, dense, embedder, reranker, clock)


def _vectors(pack: DomainPack, chunks: list[Chunk]) -> NDArray[np.float32]:
    if pack.embeddings_dir is None:
        raise StoreError(f"pack {pack.name} has no [embeddings]")
    stored = load_store(pack.embeddings_dir)
    try:
        return np.array([stored[key(embedded_text(chunk, READING))] for chunk in chunks])
    except KeyError:
        raise StoreError("a section has no vector: run `make embed`") from None
