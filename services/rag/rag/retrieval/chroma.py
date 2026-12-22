"""Dense retrieval through Chroma, the vector store the application uses (ADR 0005, 0013).

Chroma is a small database for vectors: it keeps them on disk with metadata next to each one
(visibility, tier, legal version) and finds the closest ones to a question. To find them without
comparing the question with every vector, it builds an *HNSW* index: a graph in which every vector
is linked to a few close neighbours, walked from an entry point towards ever closer vectors. The
walk skips most comparisons, which is what makes millions of vectors searchable, and it can stop
before the true closest one. This module is checked against the exact search of
:mod:`rag.retrieval.dense` (``python -m rag.eval.chroma_check``).

The folder is a generated index (CLAUDE.md, rule 5): it is rebuilt from the committed vectors
whenever they, the chunks or who may see them change, and never committed. The visibility filter
is part of the query itself (``where``), so hidden chunks are left out before anything is ranked
(ADR 0006), never removed from a list already cut to ``top``.

Chroma's anonymous usage statistics are switched off: nothing leaves the machine (rule 6).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence, Set
from pathlib import Path
from typing import Literal

import chromadb
import numpy as np
from chromadb.api.types import Where
from chromadb.config import Settings
from numpy.typing import NDArray

from rag.ingest.chunking import Chunk
from rag.retrieval.dense import DenseHit, _unit, check_query

SPACE = "cosine"
SEARCH_EF = 400
"""How many candidates the HNSW walk keeps while it searches (``ef_search``). Chroma's default,
100, missed true neighbours in the top 25 of several golden questions, differently from one build
to the next; 400 missed none (``eval/reports/2026-12-21-dense-chroma-vs-exact.md``). At 475
sections that is close to visiting them all: re-measure when the corpus grows."""


def _metadata(chunk: Chunk) -> dict[str, str]:
    """What a search may filter on. Chroma refuses empty values, so a missing one is left out."""
    fields = {
        "visibility": chunk.visibility,
        "tier": chunk.tier,
        "document_id": chunk.document_id,
        "version": chunk.version,
    }
    return {name: value for name, value in fields.items() if value is not None}


def index_fingerprint(
    chunks: Sequence[Chunk], vectors: NDArray[np.float32], search_ef: int = SEARCH_EF
) -> str:
    """Changes with anything stored in the collection: ids, metadata, vectors and settings."""
    stored = [SPACE, search_ef, [[c.id, _metadata(c)] for c in chunks]]
    digest = hashlib.sha256(json.dumps(stored).encode("utf-8"))
    digest.update(np.ascontiguousarray(vectors, dtype=np.float32).tobytes())
    return digest.hexdigest()[:16]


class ChromaIndex:
    def __init__(
        self,
        directory: Path,
        name: str,
        chunks: Sequence[Chunk],
        vectors: NDArray[np.float32],
        search_ef: int = SEARCH_EF,
    ) -> None:
        """Opens collection ``name`` in ``directory``, rebuilding it unless it holds exactly these
        chunks and vectors. ``rebuilt`` says whether it was."""
        if vectors.ndim != 2 or len(vectors) != len(chunks):
            raise ValueError(f"expected one vector per chunk, got {vectors.shape}, {len(chunks)}")
        self._chunks = {chunk.id: chunk for chunk in chunks}
        self._dimensions = vectors.shape[1]
        self._client = chromadb.PersistentClient(
            path=str(directory), settings=Settings(anonymized_telemetry=False)
        )
        fingerprint = index_fingerprint(chunks, vectors, search_ef)
        names = {collection.name for collection in self._client.list_collections()}
        if name in names:
            existing = self._client.get_collection(name)
            metadata = existing.metadata or {}
            if metadata.get("fingerprint") == fingerprint and existing.count() == len(chunks):
                self._collection = existing
                self.rebuilt = False
                return
            self._client.delete_collection(name)
        self._collection = self._client.create_collection(
            name,
            metadata={
                "hnsw:space": SPACE,
                "hnsw:search_ef": search_ef,
                "fingerprint": fingerprint,
            },
            embedding_function=None,
        )
        unit = _unit(vectors)
        batch = self._client.get_max_batch_size()
        for start in range(0, len(chunks), batch):
            part = chunks[start : start + batch]
            self._collection.add(
                ids=[chunk.id for chunk in part],
                embeddings=unit[start : start + batch],
                metadatas=[_metadata(chunk) for chunk in part],
            )
        self.rebuilt = True

    def search(
        self, question: NDArray[np.float32], visible: Set[str], top: int = 25
    ) -> list[DenseHit]:
        """The closest chunks to a question's vector, best first, among those the caller may see.

        Same contract as :meth:`rag.retrieval.dense.DenseIndex.search`. The score is
        ``1 - distance``: Chroma's cosine distance is one minus the cosine similarity, computed in
        32-bit numbers, so it can differ from the exact search in the seventh decimal.
        """
        check_query(question, visible, self._dimensions)
        if not visible:
            return []
        allowed: dict[Literal["$in", "$nin"], list[str | int | float | bool]] = {
            "$in": [*sorted(visible)]
        }
        where: Where = {"visibility": allowed}
        result = self._collection.query(
            query_embeddings=_unit(question).reshape(1, -1),
            n_results=top,
            where=where,
            include=["distances"],
        )
        distances = result["distances"]
        if distances is None:
            raise RuntimeError("Chroma returned no distances")
        return [
            DenseHit(self._chunks[id], 1.0 - float(distance))
            for id, distance in zip(result["ids"][0], distances[0], strict=True)
        ]
