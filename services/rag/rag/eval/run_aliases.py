"""Today's ranking without aliases, and what it needs computed.

The design is docs/superpowers/specs/2026-12-31-alias-retirement-design.md.

Aliases are words written by hand into a document because people use them and the text does not.
Only BM25 reads them. The ranking without them is today's best one (``rag.eval.run_rerank``,
ADR 0015) on a BM25 that leaves them out; the vectors stay the same, since aliases were never
embedded.

It is compared on the golden set and on fresh questions, whose author never saw an alias. The pack
names them as ``fresh_set``. That is also the switch: while it is named, ``make embed`` and
``make rerank`` ask :func:`fresh_cases` and :func:`alias_pairs` what is needed on top.
"""

from __future__ import annotations

from collections.abc import Sequence

from rag.domain import VISIBLE_TO, DomainPack
from rag.embed.inputs import embedded_text
from rag.embed.store import load_store
from rag.eval.dataset import Case, accepted, load_cases
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rewrite import READING, TOP_STAGE
from rag.ingest.chunking import Chunk
from rag.rerank.inputs import Pair
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.rerank import DEPTH
from rag.retrieval.tokenizer import Tokenizer


def fresh_cases(pack: DomainPack) -> list[Case]:
    """The fresh questions, once the owner has accepted them all: nothing may be computed for a
    question that can still change."""
    if pack.fresh_set is None:
        return []
    cases = load_cases(pack.fresh_set)
    accepted(cases)
    return cases


def bare_index(pack: DomainPack, chunks: Sequence[Chunk]) -> BM25Index:
    """BM25 as it would be if no document had an alias."""
    if pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} has no [tokenizer], which BM25 needs")
    return BM25Index(chunks, Tokenizer(pack.tokenizer), aliases=False)


def alias_pairs(
    pack: DomainPack, chunks: Sequence[Chunk], asked: Sequence[tuple[str, str]]
) -> list[Pair]:
    """What the reranker reads after a search without aliases, for each question and audience. The
    search leaves out what the audience may not see before it ranks (ADR 0006)."""
    if pack.fresh_set is None:
        return []
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    vectors = load_store(pack.embeddings_dir)
    index = hybrid_index(TOP_STAGE, bare_index(pack, chunks), chunks, vectors)
    return [
        Pair(question, embedded_text(hit.chunk, READING))
        for question, audience in asked
        for hit in index.search(
            question,
            vector_of(vectors, question, f"question {question!r}"),
            VISIBLE_TO[audience],
            DEPTH,
        )
    ]
