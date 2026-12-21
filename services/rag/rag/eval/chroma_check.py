"""Check Chroma against the exact search: same passages, same order, and how long each takes.

Chroma finds neighbours by walking an HNSW graph (:mod:`rag.retrieval.chroma`), which may miss one.
The exact search compares every vector, so it cannot. For every golden question, searched as its
audience, this compares the two top lists at several depths:

- *same set*: the top k holds the same passages, in any order;
- *same order*: and in the same order. Two passages with equal scores may swap without anything
  being wrong, which is why both are counted.

It fails when Chroma's top list misses a passage the exact search returns, so CI notices when a
corpus change or a Chroma upgrade makes ``SEARCH_EF`` too small. It also times both stores on the
same questions. At a few hundred passages both are expected to
take about a millisecond, the case ADR 0005 predicted; the numbers say whether that holds.

Usage:
    python -m rag.eval.chroma_check [--out-dir ...]
"""

from __future__ import annotations

import argparse
import shutil
import statistics
import tempfile
import time
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import chromadb
import numpy as np
from numpy.typing import NDArray

from rag.domain import VISIBLE_TO, active_pack
from rag.embed.inputs import VARIANTS, embedded_text, key
from rag.embed.store import Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.run_dense import CHROMA_DIR, TOP
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.chroma import SEARCH_EF, ChromaIndex
from rag.retrieval.dense import DenseIndex, VectorSearch

REPO_ROOT = Path(__file__).resolve().parents[4]
KS = (1, 5, 12, 25)
SWEEP_EFS = (100, 200, SEARCH_EF)
SWEEP_BUILDS = 8

type Query = tuple[NDArray[np.float32], Set[str]]


@dataclass(frozen=True)
class Agreement:
    questions: int
    same_set: int
    same_order: int
    differing: tuple[str, ...]
    """Cases whose top k holds different passages."""


def agreement(
    results: Mapping[str, Sequence[str]],
    reference: Mapping[str, Sequence[str]],
    ks: Sequence[int] = KS,
) -> dict[int, Agreement]:
    """How often ``results`` returns what ``reference`` does, at each depth k."""
    if missing := set(results) ^ set(reference):
        raise ValueError(f"cases in only one of the runs: {sorted(missing)}")
    rows = {}
    for k in ks:
        same_set = same_order = 0
        differing = []
        for case in sorted(results):
            got, want = list(results[case][:k]), list(reference[case][:k])
            if set(got) == set(want):
                same_set += 1
                same_order += got == want
            else:
                differing.append(case)
        rows[k] = Agreement(len(results), same_set, same_order, tuple(differing))
    return rows


def disagreements(by_variant: Mapping[str, Mapping[int, Agreement]]) -> list[str]:
    """Variants whose deepest top list misses a passage the exact search returns.

    Order alone is not counted: equal scores may swap. A missing passage is a neighbour HNSW did
    not find, and fails the check.
    """
    out = []
    for variant, rows in by_variant.items():
        k = max(rows)
        if missed := rows[k].differing:
            out.append(f"{variant}: {', '.join(missed)} at top {k}")
    return out


def time_queries(index: VectorSearch, queries: Sequence[Query], top: int) -> tuple[float, float]:
    """Median and slowest query in milliseconds, after one untimed warm-up query."""
    index.search(*queries[0], top=top)
    times = []
    for question, visible in queries:
        start = time.perf_counter()
        index.search(question, visible, top=top)
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times), max(times)


@dataclass(frozen=True)
class SweepRow:
    search_ef: int
    differing: tuple[int, ...]
    """Per build: questions whose top list differs from the exact one, in passages or order."""
    median_ms: float


def sweep(
    chunks: Sequence[Chunk],
    rows: NDArray[np.float32],
    queries: Sequence[Query],
    reference: Sequence[Sequence[str]],
    search_efs: Sequence[int] = SWEEP_EFS,
    builds: int = SWEEP_BUILDS,
    top: int = TOP,
) -> list[SweepRow]:
    """How often HNSW misses the exact top list at each search breadth, over several builds.

    A build places vectors in the graph at random levels, so two builds of the same vectors can
    miss different neighbours: one build says little, several say how often it happens.
    """
    out = []
    for search_ef in search_efs:
        differing, times = [], []
        for _ in range(builds):
            scratch = Path(tempfile.mkdtemp())
            try:
                index = ChromaIndex(scratch, "sweep", chunks, rows, search_ef=search_ef)
                found = [
                    [hit.chunk.id for hit in index.search(q, visible, top)]
                    for q, visible in queries
                ]
                differing.append(
                    sum(got != list(want) for got, want in zip(found, reference, strict=True))
                )
                times.append(time_queries(index, queries, top)[0])
            finally:
                shutil.rmtree(scratch, ignore_errors=True)
        out.append(SweepRow(search_ef, tuple(differing), statistics.median(times)))
    return out


@dataclass(frozen=True)
class VariantCheck:
    variant: str
    agreement: dict[int, Agreement]
    largest_gap: float
    exact_ms: tuple[float, float]
    chroma_ms: tuple[float, float]
    build_s: float
    sweep: list[SweepRow]


def check_variant(
    chunks: Sequence[Chunk], cases: Sequence[Case], vectors: Vectors, variant: str, directory: Path
) -> VariantCheck:
    rows = np.array([vectors[key(embedded_text(c, variant))] for c in chunks])
    queries = [(vectors[key(c.question)], VISIBLE_TO[c.audience]) for c in cases]
    exact = DenseIndex(chunks, rows)

    scratch = Path(tempfile.mkdtemp())
    try:
        start = time.perf_counter()
        ChromaIndex(scratch, "timing", chunks, rows)
        build_s = time.perf_counter() - start
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    chroma = ChromaIndex(directory, f"sections-{variant}", chunks, rows)

    found, reference, gap = {}, {}, 0.0
    for case, (question, visible) in zip(cases, queries, strict=True):
        got, want = chroma.search(question, visible, TOP), exact.search(question, visible, TOP)
        found[case.id] = [hit.chunk.id for hit in got]
        reference[case.id] = [hit.chunk.id for hit in want]
        scores = {hit.chunk.id: hit.score for hit in want}
        gap = max(
            [gap, *(abs(hit.score - scores[hit.chunk.id]) for hit in got if hit.chunk.id in scores)]
        )
    return VariantCheck(
        variant,
        agreement(found, reference),
        gap,
        time_queries(exact, queries, TOP),
        time_queries(chroma, queries, TOP),
        build_s,
        sweep(chunks, rows, queries, [reference[case.id] for case in cases]),
    )


def render(checks: Sequence[VariantCheck], chunks: int, hnsw: Mapping[str, object]) -> str:
    settings = ", ".join(f"{name}={value}" for name, value in sorted(hnsw.items()))
    lines = [
        f"# Dense retrieval: Chroma next to exact search — {date.today().isoformat()}",
        "",
        f"Chroma {chromadb.__version__}, embedded, cosine space, HNSW {settings}. {chunks} "
        f"sections; every golden question searched as its audience, top {TOP}. Produced by "
        "`python -m rag.eval.chroma_check`.",
        "",
        "## Same passages as exact search",
        "",
        "| Variant | k | Same set | Same order | Differing cases |",
        "|---|---:|---:|---:|---|",
    ]
    for check in checks:
        for k, row in check.agreement.items():
            differing = ", ".join(row.differing) or "none"
            lines.append(
                f"| {check.variant} | {k} | {row.same_set}/{row.questions} "
                f"| {row.same_order}/{row.questions} | {differing} |"
            )
    lines += [
        "",
        "Largest score difference on a passage both returned: "
        + ", ".join(f"{c.variant} {c.largest_gap:.1e}" for c in checks)
        + ".",
        "",
        "## Time",
        "",
        "One query, in milliseconds, on this machine; building the collection, in seconds.",
        "",
        "| Variant | Exact median | Exact slowest | Chroma median | Chroma slowest "
        "| Chroma build |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for c in checks:
        lines.append(
            f"| {c.variant} | {c.exact_ms[0]:.2f} | {c.exact_ms[1]:.2f} "
            f"| {c.chroma_ms[0]:.2f} | {c.chroma_ms[1]:.2f} | {c.build_s:.2f} |"
        )
    lines += [
        "",
        "## Search breadth",
        "",
        f"`ef_search` is how many candidates the HNSW walk keeps; {SEARCH_EF} is the setting used "
        f"above (`rag/retrieval/chroma.py`). Each breadth is built {SWEEP_BUILDS} times: per "
        f"build, the questions whose top {TOP} differs from the exact one, in passages or order.",
        "",
        "| Variant | ef_search | Questions differing, per build | Median query (ms) |",
        "|---|---:|---|---:|",
    ]
    for c in checks:
        for breadth in c.sweep:
            per_build = ", ".join(str(n) for n in breadth.differing)
            lines.append(
                f"| {c.variant} | {breadth.search_ef} | {per_build} | {breadth.median_ms:.2f} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "reports")
    args = parser.parse_args(argv)

    pack = active_pack()
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    chunks = chunk_corpus(read_corpus(pack), pack)
    cases = load_cases(pack.golden_set)
    vectors = load_store(pack.embeddings_dir)
    directory = CHROMA_DIR / pack.name
    checks = [check_variant(chunks, cases, vectors, v, directory) for v in VARIANTS]

    client = chromadb.PersistentClient(
        path=str(directory), settings=chromadb.config.Settings(anonymized_telemetry=False)
    )
    configuration = client.get_collection(f"sections-{VARIANTS[0]}").configuration
    hnsw = dict(configuration.get("hnsw") or {})
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{date.today().isoformat()}-dense-chroma-vs-exact.md"
    out.write_text(render(checks, len(chunks), hnsw), encoding="utf-8")
    print(out)
    if failed := disagreements({c.variant: c.agreement for c in checks}):
        raise SystemExit("Chroma misses passages the exact search finds: " + "; ".join(failed))


if __name__ == "__main__":
    main()
