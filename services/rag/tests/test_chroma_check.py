"""How Chroma's rankings are compared with the exact search's, and how queries are timed."""

from __future__ import annotations

import time
from collections.abc import Set
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from numpy.typing import NDArray

from rag.domain import INTERNAL, PUBLIC, load_pack
from rag.eval.chroma_check import Agreement, agreement, disagreements, sweep, time_queries
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.dense import DenseHit, DenseIndex

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "minimal_pack"


def test_identical_runs_agree_everywhere() -> None:
    run = {"q1": ["a", "b", "c"], "q2": ["c", "b", "a"]}
    for k, row in agreement(run, dict(run), ks=(1, 2, 3)).items():
        assert row.same_set == row.same_order == row.questions == 2, k
        assert row.differing == ()


def test_swapped_ties_count_as_same_set_not_same_order() -> None:
    rows = agreement({"q1": ["a", "b", "c"]}, {"q1": ["b", "a", "c"]}, ks=(1, 2, 3))
    assert rows[1].same_set == 0
    assert rows[1].differing == ("q1",)
    for k in (2, 3):
        assert rows[k].same_set == 1
        assert rows[k].same_order == 0
        assert rows[k].differing == ()


def test_missing_case_raises() -> None:
    with pytest.raises(ValueError, match="q2"):
        agreement({"q1": ["a"], "q2": ["a"]}, {"q1": ["a"]})


class Slow:
    def search(
        self, question: NDArray[np.float32], visible: Set[str], top: int = 25
    ) -> list[DenseHit]:
        time.sleep(0.001)
        return []


def test_time_queries_returns_median_and_max() -> None:
    queries = [(np.ones(2, dtype=np.float32), {"public"})] * 5
    median, slowest = time_queries(Slow(), queries, top=5)
    assert median >= 1
    assert slowest >= median


def test_sweep_counts_differences_per_build() -> None:
    pack = load_pack(FIXTURE)
    template = chunk_corpus(read_corpus(pack), pack)[0]
    chunks = [
        replace(template, id=f"c{i:02d}", visibility=PUBLIC if i % 2 else INTERNAL)
        for i in range(40)
    ]
    rng = np.random.default_rng(0)
    rows = rng.standard_normal((40, 8)).astype(np.float32)
    queries = [(q, {PUBLIC}) for q in rng.standard_normal((5, 8)).astype(np.float32)]
    exact = DenseIndex(chunks, rows)
    reference = [[h.chunk.id for h in exact.search(q, v, 10)] for q, v in queries]

    rows_out = sweep(chunks, rows, queries, reference, search_efs=(50, 400), builds=2, top=10)
    assert [row.search_ef for row in rows_out] == [50, 400]
    for row in rows_out:
        assert row.differing == (0, 0)  # 40 vectors: any walk finds them all
        assert row.median_ms > 0


def test_disagreements_name_each_variant_whose_deepest_top_differs() -> None:
    same = {25: Agreement(110, 110, 110, ())}
    shuffled = {25: Agreement(110, 110, 108, ())}
    missing = {1: Agreement(110, 110, 110, ()), 25: Agreement(110, 109, 109, ("q019",))}
    assert disagreements({"text": same, "header": shuffled}) == []
    assert disagreements({"text": missing, "header": same}) == ["text: q019 at top 25"]
