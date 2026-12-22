"""The index benchmark on a few hundred random vectors."""

from __future__ import annotations

import numpy as np
import pytest
from numpy.typing import NDArray

from rag.eval.index_benchmark import (
    Row,
    benchmark,
    flat,
    hnsw,
    ivf,
    recall,
    render,
    search_one_by_one,
)


def unit(count: int, seed: int) -> NDArray[np.float32]:
    rows = np.random.default_rng(seed).standard_normal((count, 16)).astype(np.float32)
    out: NDArray[np.float32] = rows / np.linalg.norm(rows, axis=1, keepdims=True)
    return out


VECTORS, QUERIES = unit(400, 0), unit(20, 1)
EXACT = np.argsort(-(QUERIES @ VECTORS.T), axis=1, kind="stable")[:, :25]


@pytest.fixture(scope="module")
def rows() -> list[Row]:
    return benchmark(VECTORS, QUERIES, builds=2)


def test_recall_counts_shared_passages_not_their_order() -> None:
    truth = np.array([[1, 2, 3, 4], [5, 6, 7, 8]])
    assert recall(np.array([[4, 3, 2, 1], [5, 6, 7, 8]]), truth, 4) == 1
    assert recall(np.array([[2, 1, 9, 9], [5, 0, 7, 8]]), truth, 2) == 0.75


def test_padding_is_not_a_hit() -> None:
    assert recall(np.array([[1, -1, -1]]), np.array([[1, 2, 3]]), 3) == pytest.approx(1 / 3)
    assert recall(np.array([[1, -1]]), np.array([[1, -1]]), 2) == 1  # only one passage exists


def test_flat_is_exact(rows: list[Row]) -> None:
    assert rows[0].index == "Flat"
    assert rows[0].recall12 == rows[0].recall25 == (1.0, 1.0)
    found, _ = search_one_by_one(flat(VECTORS), QUERIES)
    assert found.tolist() == EXACT.tolist()  # and not only equal to itself


def test_searching_every_list_is_exact() -> None:
    index = ivf(VECTORS)
    index.nprobe = 1000  # more than there are
    found, _ = search_one_by_one(index, QUERIES)
    assert recall(found, EXACT, 25) == 1


def test_reordered_builds_report_original_ids() -> None:
    order = np.random.default_rng(3).permutation(len(VECTORS))
    index = hnsw(VECTORS[order])
    index.hnsw.efSearch = 400
    found, _ = search_one_by_one(index, QUERIES, order)
    assert recall(found, EXACT, 25) >= 0.99


def test_every_setting_has_a_row_with_time_and_size(rows: list[Row]) -> None:
    assert [row.index for row in rows] == ["Flat"] + ["HNSW"] * 4 + ["IVF"] * 5
    for row in rows:
        assert row.size == 400
        assert 0 < row.median_ms <= row.p95_ms
        assert row.build_s > 0
        assert row.megabytes >= VECTORS.nbytes / 1e6
        for lowest, highest in (row.recall12, row.recall25):
            assert 0 < lowest <= highest <= 1


def test_the_report_has_a_table_per_size(rows: list[Row]) -> None:
    report = render(rows, "Random vectors.")
    assert "Random vectors." in report
    assert "## 400 passages" in report
    assert report.count("| HNSW |") == 4


def test_no_setting_opens_more_groups_than_there_are(rows: list[Row]) -> None:
    """400 vectors make 20 groups: the last setting, 32, becomes "all of them"."""
    settings = [row.setting for row in rows if row.index == "IVF"]
    assert settings == [f"nprobe {n} of 20" for n in (1, 4, 8, 16, 20)]
    assert rows[-1].recall25 == (1.0, 1.0)
