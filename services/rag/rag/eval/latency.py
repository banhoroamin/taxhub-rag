"""How long does one question take, for every way of searching that Phase 2 measured?

The models run on the compute machine and the searching here, so the two are timed apart and added
*per question* (docs/superpowers/specs/2027-01-01-phase-2-exit-design.md). Only then come the median
and the 95th percentile, the time that 95 of 100 questions stay under: percentiles of steps cannot
be added, because the question that is slow in one step need not be slow in the next.

Every golden question is asked alone, after one that does not count, ``ROUNDS`` times; the median of
its rounds is its time. The language model that rewrites runs once, a round takes it minutes.

Not included: the network, loading the models, and the answer itself.

Two of the ways were dropped (ADR 0016, 0018) and have no vectors and scores in the repository. To
time them, fill ``MAINTAINED`` in ``rag/rewrite/inputs.py``, set ``MEASURED`` in
``rag/eval/run_windows.py``, and run ``make embed rerank``; undo both and run it again afterwards.

Usage:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.eval.latency
"""

from __future__ import annotations

import os
import platform
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from statistics import median

import numpy as np

from rag.compute import HOST_VARIABLE, ComputeError
from rag.domain import VISIBLE_TO, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import Vector, load_store
from rag.embed.update import seconds_on
from rag.eval import run_windows
from rag.eval.dataset import load_cases
from rag.eval.graph_check import load_following
from rag.eval.report import write_report
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, REPO_ROOT, reranked_search
from rag.eval.run_rewrite import (
    BASE,
    HYDE,
    READING,
    TOP_STAGE,
    is_rewritten,
    load_rewriting,
    rewritten_search,
)
from rag.eval.run_windows import load_windows, section_search
from rag.ingest.chunking import Chunk
from rag.ingest.windows import SIZE
from rag.rerank.inputs import Pair
from rag.rerank.store import load_scores
from rag.rerank.update import compute_on as scores_on
from rag.retrieval.dense import DenseIndex
from rag.retrieval.rerank import DEPTH
from rag.rewrite.inputs import MODEL, Request, key
from rag.rewrite.update import compute_on as rewrites_on

ROUNDS = 3


@dataclass(frozen=True)
class Step:
    name: str
    machine: str
    seconds: Sequence[float]
    """One per question, always in the same order."""


def per_question(seconds: Sequence[float], questions: int) -> list[float]:
    """The median of each question's rounds; ``seconds`` holds one whole round after the other."""
    if not questions or len(seconds) % questions:
        raise ValueError(f"{len(seconds)} times do not make whole rounds of {questions} questions")
    return [median(seconds[i::questions]) for i in range(questions)]


def total(steps: Sequence[Sequence[float]]) -> list[float]:
    return [sum(of_question) for of_question in zip(*steps, strict=True)]


def percentiles(seconds: Sequence[float]) -> tuple[float, float]:
    """Median and 95th percentile, in milliseconds."""
    middle, high = np.percentile(seconds, [50, 95]) * 1000
    return float(middle), float(high)


def timed_here(
    search: Callable[[str, str], object], asked: Sequence[tuple[str, str]], rounds: int = ROUNDS
) -> list[float]:
    search(*asked[0])
    seconds = []
    for question, audience in list(asked) * rounds:
        start = time.perf_counter()
        search(question, audience)
        seconds.append(time.perf_counter() - start)
    return per_question(seconds, len(asked))


def report(ways: Mapping[str, Sequence[str]], steps: Mapping[str, Step], questions: int) -> str:
    """``ways`` names the steps each way of searching takes."""

    def row(label: str, seconds: Sequence[float]) -> str:
        return f"| {label} | " + " | ".join(map(_ms, percentiles(seconds))) + " |"

    lines = [
        f"# Time for one question: {date.today().isoformat()}",
        "",
        f"Each of the {questions} golden questions asked alone. The steps of a question are added, "
        "then come the median and the 95th percentile over the questions. Without the network, "
        "loading the models, and the answer itself. Produced by `make eval-latency`.",
        "",
        "| Search | Median | 95th percentile |",
        "|---|---:|---:|",
        *(row(name, total([steps[s].seconds for s in of])) for name, of in ways.items()),
        "",
        "## The steps",
        "",
        "| Step | Machine | Median | 95th percentile |",
        "|---|---|---:|---:|",
        *(row(f"{step.name} | {step.machine}", step.seconds) for step in steps.values()),
    ]
    return "\n".join(lines) + "\n"


def _ms(value: float) -> str:
    return f"{value:.1f} ms" if value < 10 else f"{value:,.0f} ms"


def main() -> None:
    host = os.environ.get(HOST_VARIABLE)
    if not host:
        raise SystemExit(f"set {HOST_VARIABLE} to the ssh name of the compute machine, or to local")
    if not run_windows.MEASURED:
        raise SystemExit(
            "windows and rewrites have no vectors and scores: set `MEASURED` in "
            "rag/eval/run_windows.py and fill `MAINTAINED` in rag/rewrite/inputs.py, then "
            "`make embed rerank`"
        )
    pack = active_pack()
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    vectors, scores = load_store(pack.embeddings_dir), load_scores(pack.rerank_dir).scores
    asked = [(case.question, case.audience) for case in load_cases(pack.golden_set)]

    rows = [vector_of(vectors, embedded_text(c, READING), f"section {c.id}") for c in chunks]
    dense = DenseIndex(chunks, np.array(rows))
    hybrid = hybrid_index(TOP_STAGE, lexical, chunks, vectors)
    today = reranked_search(CANDIDATES[BASE], hybrid, vectors, scores)
    rewriting = load_rewriting(pack, hybrid, vectors)
    windows = load_windows(pack, SIZE, vectors, scores)
    following = load_following(pack)

    def vector(question: str) -> Vector:
        return vector_of(vectors, question, f"question {question!r}")

    here = f"laptop ({platform.system()}, {platform.machine()})"
    searches: dict[str, tuple[str, Callable[[str, str], object]]] = {
        "bm25": ("BM25", lambda q, a: lexical.search(q, VISIBLE_TO[a])),
        "dense": ("dense, exact", lambda q, a: dense.search(vector(q), VISIBLE_TO[a])),
        "hybrid": ("hybrid", lambda q, a: hybrid.search(q, vector(q), VISIBLE_TO[a])),
        "today": ("hybrid, put in the reranker's order", today),
        "rewritten": (
            "two hybrids merged, put in order",
            rewritten_search(HYDE, rewriting, scores),
        ),
        "graph": (
            "the same as today, then references followed",
            lambda q, a: following.passages("both", q, a),
        ),
        "windows": (
            "the same as today, and on windows",
            section_search("documents", today, windows),
        ),
    }
    steps = {
        id: Step(name, here, timed_here(search, asked)) for id, (name, search) in searches.items()
    }

    def pairs(question: str, found: Sequence[Chunk]) -> list[Pair]:
        return [Pair(question, embedded_text(chunk, READING)) for chunk in found]

    read: dict[str, tuple[str, list[list[Pair]]]] = {
        "read": (
            f"reranker, {DEPTH} sections",
            [
                pairs(q, [h.chunk for h in hybrid.search(q, vector(q), VISIBLE_TO[a], DEPTH)])
                for q, a in asked
            ],
        ),
        "read rewritten": (
            f"reranker, {DEPTH} sections after rewriting",
            [pairs(q, [h.chunk for h in rewriting.hits(HYDE, q, a)]) for q, a in asked],
        ),
        "read windows": (
            f"reranker, {DEPTH} windows",
            [pairs(q, [h.chunk for h in windows.reranked(q, a)]) for q, a in asked],
        ),
    }
    requests = {
        q: Request(HYDE, rewriting.prompts[HYDE], q)
        for q, _ in asked
        if is_rewritten(q, rewriting.tokenizer)
    }
    # A question that cites a paragraph, or whose rewrite is unusable, has no second vector.
    second = {q: text for q, _ in asked for text in rewriting.texts(HYDE, q)}
    try:
        texts = [*(q for q, _ in asked), *second.values()]
        card, seconds = seconds_on(host, texts * ROUNDS)
        embedding = per_question(seconds, len(texts))
        reading = scores_on(host)({}, [of for _, all in read.values() for of in all] * ROUNDS)
        written = rewrites_on(host, MODEL)({key(r, MODEL): r for r in requests.values()})
    except ComputeError as error:
        raise SystemExit(f"{error}. Nothing was written.") from None

    steps["vector"] = Step("vector of the question", card, embedding[: len(asked)])
    of_second = dict(zip(second, embedding[len(asked) :], strict=True))
    steps["second vector"] = Step(
        "vector of the rewrite", card, [of_second.get(q, 0.0) for q, _ in asked]
    )
    took = per_question(reading.seconds, len(read) * len(asked))
    for i, (id, (name, _)) in enumerate(read.items()):
        steps[id] = Step(name, card, took[i * len(asked) : (i + 1) * len(asked)])
    steps["rewrite"] = Step(
        f"rewriting with {MODEL.name}",
        card,
        [written.seconds[key(requests[q], MODEL)] if q in requests else 0.0 for q, _ in asked],
    )
    ways = {
        "BM25": ["bm25"],
        "Dense": ["vector", "dense"],
        "Hybrid": ["vector", "hybrid"],
        "Hybrid + rerank (kept)": ["vector", "today", "read"],
        f"+ query rewriting (`{HYDE}`)": [
            "rewrite",
            "vector",
            "second vector",
            "rewritten",
            "read rewritten",
        ],
        "+ graph (`both`)": ["vector", "graph", "read"],
        "+ windows (`documents`)": ["vector", "windows", "read", "read windows"],
    }
    text = report(ways, steps, len(asked))
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-latency.md"
    write_report(out, text)
    print(text)
    print(out)


if __name__ == "__main__":
    main()
