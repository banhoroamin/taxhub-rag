"""Search on windows, and what it needs computed (docs/superpowers/specs, 2026-12-31).

Everything but the passages is today's best ranking (``rag.eval.run_rerank``, ADR 0015): BM25 and
dense retrieval fused, the best 30 reranked, both scores averaged, a cited paragraph first. It runs
on windows of equal size (:mod:`rag.ingest.windows`), in indexes of their own, and
:mod:`rag.retrieval.windows` leads from the windows it finds back to the sections that are cited.

The vectors and scores come from ``make embed`` and ``make rerank``, which ask
:func:`window_texts` and :func:`window_pairs` what windows need. Nothing, while ``MEASURED`` is off.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from rag.domain import VISIBLE_TO, DomainPack
from rag.embed.inputs import embedded_text
from rag.embed.store import Vector, Vectors, load_store
from rag.eval.dataset import load_cases
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import CANDIDATES as HYBRIDS
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, RerankedSearch, reranked_search
from rag.eval.run_rewrite import BASE, READING, TOP_STAGE
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.ingest.windows import SIZE, cut_corpus, stands_for
from rag.rerank.inputs import Pair
from rag.retrieval.bm25 import BM25Index, Hit
from rag.retrieval.dense import DenseHit, DenseIndex
from rag.retrieval.hybrid import HybridHit
from rag.retrieval.rerank import DEPTH
from rag.retrieval.tokenizer import Tokenizer
from rag.retrieval.windows import WAYS, SectionHit

MEASURED = False
"""Whether ``make embed`` and ``make rerank`` keep the windows' vectors and scores. Off: an
experiment should not cost work at every change of the corpus. To measure again, set it to ``True``,
then ``make embed``, then ``make rerank``. Switched off again, the same two commands remove what
was added."""

SIZES = (SIZE, 2000)
"""Characters in a window. Only the first is a candidate; the second, a common default, is measured
to see what length does at each stage."""

VARIANT = HYBRIDS[TOP_STAGE][1]
"""What is embedded of a window: the same as of a section in today's hybrid."""


def _lexical_index(pack: DomainPack, windows: Sequence[Chunk]) -> BM25Index:
    """BM25 over the windows of one size alone: how rare a word is and how long a passage is on
    average must come from the windows, not from the sections too."""
    if pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} has no [tokenizer], which BM25 needs")
    return BM25Index(windows, Tokenizer(pack.tokenizer))


def window_texts(pack: DomainPack) -> list[str]:
    """The text of every window, in both sizes: each needs a vector."""
    if not MEASURED:
        return []
    documents = read_corpus(pack)
    sections = chunk_corpus(documents, pack)
    return [
        embedded_text(window, VARIANT)
        for size in SIZES
        for window in cut_corpus(documents, sections, size)
    ]


def window_pairs(
    pack: DomainPack, chunks: Sequence[Chunk], asked: Sequence[tuple[str, str]]
) -> list[Pair]:
    """What the reranker reads after a search on windows, given the sections and every question
    with its audience. The large windows are no candidate, so they are only read for the golden
    questions among those asked.
    """
    if not MEASURED:
        return []
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    vectors, documents = load_store(pack.embeddings_dir), read_corpus(pack)
    golden = {case.question for case in load_cases(pack.golden_set)}
    asked_golden = [(question, audience) for question, audience in asked if question in golden]
    pairs: list[Pair] = []
    for size in SIZES:
        windows = cut_corpus(documents, chunks, size)
        index = hybrid_index(TOP_STAGE, _lexical_index(pack, windows), windows, vectors)
        for question, audience in asked if size == SIZE else asked_golden:
            vector = vector_of(vectors, question, f"question {question!r}")
            hits = index.search(question, vector, VISIBLE_TO[audience], DEPTH)
            pairs += [Pair(question, embedded_text(hit.chunk, READING)) for hit in hits]
    return pairs


@dataclass(frozen=True)
class WindowSearch:
    """Today's search on windows of one size, open at every stage. Each stage takes a question and
    its audience, and leaves out what the audience may not see before it ranks (ADR 0006)."""

    bm25: Callable[[str, str], list[Hit]]
    dense: Callable[[str, str], list[DenseHit]]
    hybrid: Callable[[str, str], list[HybridHit]]
    reranked: RerankedSearch
    sections_of: Mapping[str, Sequence[Chunk]]
    """For the id of every window the sections it stands for, also when there are none."""


def load_windows(
    pack: DomainPack, size: int, vectors: Vectors, scores: Mapping[str, float]
) -> WindowSearch:
    documents = read_corpus(pack)
    sections = chunk_corpus(documents, pack)
    windows = cut_corpus(documents, sections, size)
    rows = [vector_of(vectors, embedded_text(w, VARIANT), f"window {w.id}") for w in windows]
    lexical, dense = _lexical_index(pack, windows), DenseIndex(windows, np.array(rows))
    hybrid = hybrid_index(TOP_STAGE, lexical, windows, vectors)

    def asked(question: str) -> Vector:
        return vector_of(vectors, question, f"question {question!r}")

    return WindowSearch(
        bm25=lambda question, audience: lexical.search(question, VISIBLE_TO[audience]),
        dense=lambda question, audience: dense.search(asked(question), VISIBLE_TO[audience]),
        hybrid=lambda question, audience: hybrid.search(
            question, asked(question), VISIBLE_TO[audience]
        ),
        reranked=reranked_search(CANDIDATES[BASE], hybrid, vectors, scores),
        sections_of={window.id: stands_for(window, sections) for window in windows},
    )


def section_search(
    way: str, today: RerankedSearch, windows: WindowSearch
) -> Callable[[str, str], list[SectionHit]]:
    """Search in windows, answer with sections, in one of ``WAYS``."""

    def search(question: str, audience: str) -> list[SectionHit]:
        found = windows.reranked(question, audience)
        return WAYS[way](today(question, audience), found, windows.sections_of)

    return search
