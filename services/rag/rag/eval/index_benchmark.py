"""What an approximate vector index gains, and what it loses (ADR 0005).

Finding the passages closest to a question means comparing vectors. Three ways, from FAISS, a
library of such indexes:

- **Flat** compares the question with every vector. Always right, and twice the passages take twice
  the time. It is the reference the others are measured against.
- **HNSW** links every vector to a few close neighbours and walks from one to the next, ever
  closer to the question. ``efSearch`` is how many candidates the walk keeps in view: more means
  fewer misses and more time.
- **IVF** first sorts the vectors into groups, each with a centre, and then looks only into the
  groups whose centres are closest to the question. ``nprobe`` is how many groups it opens. A
  passage just over the border of an unopened group is missed.

*Recall* is the share of the true closest passages that an index returns. It says "the same as the
exact search", not "the right answer to the question".

HNSW and IVF depend on the order in which vectors arrive, so each is built several times with the
passages shuffled, and the lowest and highest recall are reported.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import groupby
from typing import Any

import faiss
import numpy as np
from numpy.typing import NDArray

TOP = 25
NEIGHBOURS = 16
EF_CONSTRUCTION = 100
EF_SEARCH = (50, 100, 200, 400)
NPROBE = (1, 4, 8, 16, 32)

type Vectors = NDArray[np.float32]
type Ids = NDArray[np.int64]


@dataclass(frozen=True)
class Row:
    size: int
    index: str
    setting: str
    recall12: tuple[float, float]
    """Lowest and highest over the builds."""
    recall25: tuple[float, float]
    median_ms: float
    p95_ms: float
    """95 of 100 queries are at least this fast."""
    build_s: float
    megabytes: float


def recall(found: Ids, truth: Ids, k: int) -> float:
    """Mean share of the true top k that is in the found top k. FAISS fills up a short answer
    with -1, which is no passage."""
    shares = []
    for got, want in zip(found[:, :k], truth[:, :k], strict=True):
        wanted = set(want.tolist()) - {-1}
        shares.append(len(wanted & set(got.tolist())) / len(wanted))
    return float(np.mean(shares))


def flat(vectors: Vectors) -> Any:
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    return index


def hnsw(vectors: Vectors) -> Any:
    index = faiss.IndexHNSWFlat(vectors.shape[1], NEIGHBOURS, faiss.METRIC_INNER_PRODUCT)
    index.hnsw.efConstruction = EF_CONSTRUCTION
    index.add(vectors)
    return index


def groups(count: int) -> int:
    return max(1, round(math.sqrt(count)))


def ivf(vectors: Vectors) -> Any:
    centres = faiss.IndexFlatIP(vectors.shape[1])
    index = faiss.IndexIVFFlat(
        centres, vectors.shape[1], groups(len(vectors)), faiss.METRIC_INNER_PRODUCT
    )
    index.train(vectors)
    index.add(vectors)
    return index


@contextmanager
def _one_thread() -> Iterator[None]:
    """A server answers many questions at once, so one question gets one processor core."""
    before = faiss.omp_get_max_threads()
    faiss.omp_set_num_threads(1)
    try:
        yield
    finally:
        faiss.omp_set_num_threads(before)


def search_one_by_one(
    index: Any, queries: Vectors, order: Ids | None = None
) -> tuple[Ids, list[float]]:
    """The top passages of every query, and the milliseconds each took. ``order`` maps positions in
    a shuffled index back to the original ones."""
    found, times = [], []
    with _one_thread():
        index.search(queries[:1], TOP)  # warm-up, not timed
        for query in queries:
            start = time.perf_counter()
            _, ids = index.search(query[None], TOP)
            times.append((time.perf_counter() - start) * 1000)
            found.append(ids[0])
    result = np.array(found)
    if order is not None:
        result = np.where(result >= 0, order[result], -1)
    return result, times


def _measure(
    name: str,
    build: Callable[[Vectors], Any],
    settings: Sequence[tuple[str, Callable[[Any], None]]],
    vectors: Vectors,
    queries: Vectors,
    truth: Ids,
    orders: Sequence[Ids],
) -> list[Row]:
    """One row per setting. A setting only changes the search, so one build serves them all."""
    recalls: dict[str, list[tuple[float, float]]] = {label: [] for label, _ in settings}
    times: dict[str, list[float]] = {label: [] for label, _ in settings}
    build_times, megabytes = [], 0.0
    for order in orders:
        shuffled = vectors[order]
        start = time.perf_counter()
        index = build(shuffled)
        build_times.append(time.perf_counter() - start)
        megabytes = faiss.serialize_index(index).nbytes / 1e6
        for label, apply in settings:
            apply(index)
            found, took = search_one_by_one(index, queries, order)
            recalls[label].append((recall(found, truth, 12), recall(found, truth, 25)))
            times[label] += took
    rows = []
    for label, _ in settings:
        at12, at25 = zip(*recalls[label], strict=True)
        rows.append(
            Row(
                size=len(vectors),
                index=name,
                setting=label,
                recall12=(min(at12), max(at12)),
                recall25=(min(at25), max(at25)),
                median_ms=float(np.median(times[label])),
                p95_ms=float(np.percentile(times[label], 95)),
                build_s=float(np.median(build_times)),
                megabytes=megabytes,
            )
        )
    return rows


def _ef(value: int) -> Callable[[Any], None]:
    def apply(index: Any) -> None:
        index.hnsw.efSearch = value

    return apply


def _probe(value: int) -> Callable[[Any], None]:
    def apply(index: Any) -> None:
        index.nprobe = value

    return apply


def benchmark(vectors: Vectors, queries: Vectors, builds: int = 3, seed: int = 0) -> list[Row]:
    """Every index and setting on these vectors, which must have length 1."""
    truth, _ = search_one_by_one(flat(vectors), queries)
    rng = np.random.default_rng(seed)
    orders = [rng.permutation(len(vectors)) for _ in range(builds)]
    unshuffled = [np.arange(len(vectors))] * builds
    ef = [(f"efSearch {value}", _ef(value)) for value in EF_SEARCH]
    lists = groups(len(vectors))
    # A small collection has fewer groups than the largest setting: that one opens all of them.
    opened = dict.fromkeys(min(value, lists) for value in NPROBE)
    probes = [(f"nprobe {value} of {lists}", _probe(value)) for value in opened]
    return [
        *_measure("Flat", flat, [("exact", lambda _: None)], vectors, queries, truth, unshuffled),
        *_measure("HNSW", hnsw, ef, vectors, queries, truth, orders),
        *_measure("IVF", ivf, probes, vectors, queries, truth, orders),
    ]


def _range(values: tuple[float, float]) -> str:
    low, high = (f"{value:.3f}" for value in values)
    return low if low == high else f"{low} to {high}"


def render(rows: Sequence[Row], about: str) -> str:
    lines = [
        about,
        "",
        f"FAISS {faiss.__version__}. HNSW: {NEIGHBOURS} neighbours, `efConstruction` "
        f"{EF_CONSTRUCTION}. IVF: about √n groups. Recall is the share of the exact top 12 or 25 "
        "that is returned, lowest to highest over the builds. Queries run one at a time on one "
        "core; building uses all of them. Size is the index in memory, vectors included.",
    ]
    for size, group in groupby(rows, key=lambda row: row.size):
        lines += [
            "",
            f"## {size:,} passages",
            "",
            "| Index | Setting | Recall@12 | Recall@25 | Median ms | p95 ms | Build s | MB |",
            "|---|---|---|---|---:|---:|---:|---:|",
        ]
        for r in group:
            lines.append(
                f"| {r.index} | {r.setting} | {_range(r.recall12)} | {_range(r.recall25)} "
                f"| {r.median_ms:.3f} | {r.p95_ms:.3f} | {r.build_s:.2f} | {r.megabytes:.1f} |"
            )
    return "\n".join(lines) + "\n"
