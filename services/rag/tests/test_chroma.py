"""Chroma against the exact search, on synthetic vectors, each test in its own folder."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import chromadb
import numpy as np
import pytest
from chromadb.config import Settings
from numpy.typing import NDArray

from rag.domain import INTERNAL, PUBLIC, load_pack
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.chroma import SEARCH_EF, ChromaIndex
from rag.retrieval.dense import DenseHit, DenseIndex, VectorSearch

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"
DIMS = 8


def chunks(visibilities: list[str]) -> list[Chunk]:
    pack = load_pack(FIXTURE)
    template = chunk_corpus(read_corpus(pack), pack)[0]
    return [replace(template, id=f"c{i:02d}", visibility=v) for i, v in enumerate(visibilities)]


def vectors(count: int, seed: int = 0) -> NDArray[np.float32]:
    rows = np.random.default_rng(seed).standard_normal((count, DIMS)).astype(np.float32)
    unit: NDArray[np.float32] = rows / np.linalg.norm(rows, axis=1, keepdims=True)
    return unit


def alternating(count: int = 40) -> list[Chunk]:
    return chunks([PUBLIC if i % 2 else INTERNAL for i in range(count)])


def ids(hits: list[DenseHit]) -> list[str]:
    return [hit.chunk.id for hit in hits]


def test_same_ranking_as_exact_search(tmp_path: Path) -> None:
    sections, rows = alternating(), vectors(40)
    chroma = ChromaIndex(tmp_path, "sections", sections, rows)
    exact = DenseIndex(sections, rows)
    for question in vectors(5, seed=1):
        got = chroma.search(question, {PUBLIC}, top=10)
        want = exact.search(question, {PUBLIC}, top=10)
        assert ids(got) == ids(want)
        assert [h.score for h in got] == pytest.approx([h.score for h in want], abs=1e-5)


def test_client_never_gets_an_internal_chunk_and_still_gets_top(tmp_path: Path) -> None:
    sections = chunks([PUBLIC] * 30 + [INTERNAL] * 10)
    rows = vectors(40)
    hits = ChromaIndex(tmp_path, "sections", sections, rows).search(rows[35], {PUBLIC}, top=25)
    assert len(hits) == 25
    assert {hit.chunk.visibility for hit in hits} == {PUBLIC}


def test_few_visible_chunks_return_what_exists(tmp_path: Path) -> None:
    sections = chunks([PUBLIC] * 3 + [INTERNAL] * 37)
    hits = ChromaIndex(tmp_path, "sections", sections, vectors(40)).search(
        vectors(1, seed=2)[0], {PUBLIC}, top=25
    )
    assert sorted(ids(hits)) == ["c00", "c01", "c02"]


def test_empty_visible_returns_nothing(tmp_path: Path) -> None:
    index = ChromaIndex(tmp_path, "sections", alternating(), vectors(40))
    assert index.search(vectors(1, seed=2)[0], set()) == []


def test_unknown_visibility_and_wrong_length_raise(tmp_path: Path) -> None:
    index = ChromaIndex(tmp_path, "sections", alternating(), vectors(40))
    with pytest.raises(ValueError, match="unknown visibilities"):
        index.search(vectors(1)[0], {"everyone"})
    with pytest.raises(ValueError, match="numbers"):
        index.search(np.ones(3, dtype=np.float32), {PUBLIC})


def test_reopening_unchanged_does_not_rebuild(tmp_path: Path) -> None:
    sections, rows = alternating(), vectors(40)
    assert ChromaIndex(tmp_path, "sections", sections, rows).rebuilt is True
    assert ChromaIndex(tmp_path, "sections", sections, rows).rebuilt is False


def test_changed_vectors_or_visibility_rebuild(tmp_path: Path) -> None:
    sections, rows = alternating(), vectors(40)
    ChromaIndex(tmp_path, "sections", sections, rows)

    moved = rows.copy()
    question = vectors(1, seed=3)[0]
    moved[1] = question
    index = ChromaIndex(tmp_path, "sections", sections, moved)
    assert index.rebuilt is True
    assert ids(index.search(question, {PUBLIC}, top=1)) == ["c01"]

    hidden = [replace(sections[1], visibility=INTERNAL), *sections[2:]]
    hidden.insert(0, sections[0])
    index = ChromaIndex(tmp_path, "sections", hidden, moved)
    assert index.rebuilt is True
    assert "c01" not in ids(index.search(question, {PUBLIC}, top=40))


def test_half_built_collection_is_rebuilt(tmp_path: Path) -> None:
    sections, rows = alternating(), vectors(40)
    ChromaIndex(tmp_path, "sections", sections, rows)
    raw = chromadb.PersistentClient(
        path=str(tmp_path), settings=Settings(anonymized_telemetry=False)
    )
    raw.get_collection("sections").delete(ids=["c07"])

    index = ChromaIndex(tmp_path, "sections", sections, rows)
    assert index.rebuilt is True
    assert raw.get_collection("sections").count() == 40


def test_telemetry_is_off(tmp_path: Path) -> None:
    index = ChromaIndex(tmp_path, "sections", alternating(), vectors(40))
    assert index._client.get_settings().anonymized_telemetry is False


def test_chroma_index_is_a_vector_search(tmp_path: Path) -> None:
    assert isinstance(ChromaIndex(tmp_path, "sections", alternating(), vectors(40)), VectorSearch)


def test_search_breadth_is_set_and_a_change_rebuilds(tmp_path: Path) -> None:
    sections, rows = alternating(), vectors(40)
    index = ChromaIndex(tmp_path, "sections", sections, rows)
    hnsw = index._collection.configuration["hnsw"]
    assert hnsw is not None
    assert hnsw["ef_search"] == SEARCH_EF
    assert ChromaIndex(tmp_path, "sections", sections, rows, search_ef=50).rebuilt is True
