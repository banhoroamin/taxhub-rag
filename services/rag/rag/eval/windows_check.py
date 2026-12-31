"""Decide whether windows are searched instead of sections, by a rule written before measuring.

The rule is ``RULE`` below (docs/superpowers/specs/2026-12-31-find-with-windows-design.md), printed
in the report above what it decides. The reference is today's best ranking,
``header-header-averaged-cited`` on sections, measured in the same run. The candidates are the three
ways from windows of 720 characters back to sections (:mod:`rag.retrieval.windows`). Windows of
2,000 are only shown at the stages, to see what length does there.

Usage:
    python -m rag.eval.windows_check    # → eval/reports/<date>-find-with-windows.md
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Protocol

import numpy as np

from rag.domain import PUBLIC, VISIBLE_TO, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import Vectors, load_store
from rag.eval import run_windows
from rag.eval.dataset import Case, load_cases
from rag.eval.measure import FEWER, Result, Search, first_places, measure
from rag.eval.probe_references import name_sections, probe_questions
from rag.eval.report import write_report
from rag.eval.rerank_check import changes
from rag.eval.retrieval import APP_CANDIDATES
from rag.eval.rewrite_check import REFERENCES, lower, sign_test, table_head, table_row
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, RerankedSearch, reranked_search
from rag.eval.run_rewrite import BASE, TOP_STAGE
from rag.eval.run_windows import SIZES, VARIANT, load_windows, section_search
from rag.ingest.chunking import Chunk
from rag.ingest.windows import SIZE
from rag.rerank.store import load_scores
from rag.retrieval.bm25 import BM25Index
from rag.retrieval.dense import DenseIndex
from rag.retrieval.rerank import DEPTH
from rag.retrieval.windows import WAYS, SectionHit

REPO_ROOT = Path(__file__).resolve().parents[4]
STAGES = ("BM25", "dense", "hybrid", "reranked")
"""Of today's ranking, in the order they run."""
MORE = 3
RULE = (
    "No loss on references: none of the four reference counts is lower than today.",
    "Worth a second index and a second reading by the reranker: the right document first for at "
    f"least {MORE} more questions, or the right paragraph first for at least {MORE} more. And none "
    "of these is lower: right documents first, right paragraphs first, paragraph MRR, expected "
    f"paragraphs among the first {FEWER} and among the first {APP_CANDIDATES}.",
    "From the simplest: a later candidate replaces the current choice only with at least "
    f"{MORE} more right documents first or {MORE} more right paragraphs first, and with neither of "
    "the two lower.",
    "None left: the search stays on sections.",
)
FIRST = {"documents": "documents first", "paragraphs": "paragraphs first"}
KEPT = FIRST | {
    "mrr": "MRR",
    "found6": f"found in first {FEWER}:",
    "found12": f"found in first {APP_CANDIDATES}:",
}
"""The fields of ``Result`` that a gain must not cost, in words."""

type SectionSearch = Callable[[str, str], list[SectionHit]]
"""Sections, best first, each with the window that found it."""


def choose(results: Sequence[Result], today: Result) -> tuple[str | None, list[str]]:
    """The candidate the rule picks, and a sentence per candidate. ``results`` from the simplest."""
    chosen: Result | None = None
    reasons = []
    for new in results:
        failed = _fails(1, lower(new, today, **REFERENCES))
        failed += _fails(2, _not_better(new, today, KEPT))
        if failed:
            reasons.append(f"`{new.name}` is out.{failed}")
        elif chosen is None:
            reasons.append(f"`{new.name}` passes and is the simplest left: {_gain(new, today)}.")
            chosen = new
        elif failed := _fails(3, _not_better(new, chosen, FIRST)):
            reasons.append(f"`{new.name}` does not replace `{chosen.name}`.{failed}")
        else:
            reasons.append(f"`{new.name}` replaces `{chosen.name}`: {_gain(new, chosen)}.")
            chosen = new
    return (chosen.name if chosen else None), reasons


def _fails(sentence: int, why: Sequence[str]) -> str:
    return f" Fails {sentence}: {'; '.join(why)}." if why else ""


def _gain(new: Result, old: Result) -> str:
    return (
        f"{new.documents - old.documents:+d} documents first and "
        f"{new.paragraphs - old.paragraphs:+d} paragraphs first"
    )


def _not_better(new: Result, old: Result, kept: Mapping[str, str]) -> list[str]:
    """Why ``new`` is not clearly better: it gains too little, or something in ``kept`` is lower."""
    gained = max(new.documents - old.documents, new.paragraphs - old.paragraphs)
    few = [f"{_gain(new, old)}, {MORE} more of one needed"] if gained < MORE else []
    return few + lower(new, old, **kept)


class _Found(Protocol):
    @property
    def chunk(self) -> Chunk: ...


def passages[H: _Found](search: Callable[[str, str], Sequence[H]]) -> Search:
    """``search`` without its explanations, as :func:`~rag.eval.measure.measure` wants it."""
    return lambda question, audience: [hit.chunk for hit in search(question, audience)]


def searches(
    lexical: BM25Index, chunks: Sequence[Chunk], vectors: Vectors, scores: Mapping[str, float]
) -> tuple[dict[str, Search], RerankedSearch]:
    """Every stage of today's ranking on ``lexical``, and the last one again with what explains its
    hits. No stage ranks a passage the audience may not see (ADR 0006)."""
    rows = [vector_of(vectors, embedded_text(c, VARIANT), f"section {c.id}") for c in chunks]
    dense = DenseIndex(chunks, np.array(rows))
    hybrid = hybrid_index(TOP_STAGE, lexical, chunks, vectors)
    reranked = reranked_search(CANDIDATES[BASE], hybrid, vectors, scores)

    def bm25_search(question: str, audience: str) -> list[Chunk]:
        return [hit.chunk for hit in lexical.search(question, VISIBLE_TO[audience])]

    def dense_search(question: str, audience: str) -> list[Chunk]:
        vector = vector_of(vectors, question, f"question {question!r}")
        return [hit.chunk for hit in dense.search(vector, VISIBLE_TO[audience])]

    def hybrid_search(question: str, audience: str) -> list[Chunk]:
        vector = vector_of(vectors, question, f"question {question!r}")
        return [hit.chunk for hit in hybrid.search(question, vector, VISIBLE_TO[audience])]

    found = (bm25_search, dense_search, hybrid_search, passages(reranked))
    return dict(zip(STAGES, found, strict=True)), reranked


def right_documents(search: Search, cases: Sequence[Case]) -> int:
    """Answerable questions whose first hit is in a right document. A window counts too."""
    return sum(
        best.document_id in case.expected_docs
        for case in cases
        if case.has_relevant_docs
        for best in search(case.question, case.audience)[:1]
    )


def comparison(old: Search, new: Search, cases: Sequence[Case]) -> list[str]:
    """The questions gained and lost, and how easily chance alone does the same."""
    before, after = first_places(old, cases), first_places(new, cases)
    document, paragraph = (
        sign_test(
            sum(after[id][i] and not before[id][i] for id in after),
            sum(before[id][i] and not after[id][i] for id in after),
        )
        for i in (0, 1)
    )
    return [
        *changes(before, after),
        f"- Sign test: p = {document:.2f} for the document, p = {paragraph:.2f} for the paragraph",
    ]


def first_section(case: Case, hit: SectionHit) -> str:
    """A candidate's first section, whether it is right, and the window that found it."""
    if hit.chunk.id in case.expected_spans:
        verdict = "right paragraph"
    elif hit.chunk.document_id in case.expected_docs:
        verdict = "right document"
    else:
        verdict = "wrong document"
    return f"{hit.chunk.id}, {verdict}, found by {hit.window.id if hit.window else 'no window'}"


def report(
    cases: Sequence[Case],
    probe: Sequence[tuple[Chunk, str]],
    named: Sequence[tuple[Case, str]],
    stages: Mapping[str, Mapping[str, Search]],
    candidates: Mapping[str, SectionSearch],
) -> str:
    """Measure everything and write it down. ``stages`` has a search for every stage and every kind
    of passage; today's ranking is the last stage on sections."""
    base = stages["reranked"]["sections"]
    today = measure(BASE, base, cases, probe, named)
    results = [
        measure(name, passages(search), cases, probe, named) for name, search in candidates.items()
    ]
    choice, reasons = choose(results, today)
    graded = [case for case in cases if case.has_relevant_docs]
    columns = list(stages["reranked"])
    lines = [
        f"# Find with windows, cite with sections: {date.today().isoformat()}",
        "",
        "A window is a piece of a document of fixed size, cut without regard to its sections. The "
        "candidates search in windows and answer with sections. `replace`: the windows decide "
        "alone. `documents`: the windows choose the document, today's ranking the paragraph. "
        "`averaged`: a section's score today and that of its best window count half each. "
        f"{len(graded)} golden questions; {len(probe)} generated questions that ask for a "
        f"paragraph by its number; {len(named)} golden questions with the section named. "
        "Produced by `make eval-windows`.",
        "",
        "## The stages",
        "",
        f"Questions with a right document first, of {len(graded)}: searched in sections, and in "
        "windows by their size in characters. The hybrid is the one the reranker starts from, "
        f"`{TOP_STAGE}`; the reranker reads its best {DEPTH}.",
        "",
        f"| | {' | '.join(columns)} |",
        "|---" + "|---:" * len(columns) + "|",
    ]
    for stage, searches in stages.items():
        counts = [str(right_documents(search, cases)) for search in searches.values()]
        lines.append(f"| {stage} | {' | '.join(counts)} |")
    lines += [
        "",
        "## The candidates",
        "",
        f"Windows of {SIZE} characters, against today's ranking on sections. Counts are questions "
        "with the right one first, unless the column says otherwise.",
        "",
        *table_head(cases, probe, named),
        *map(table_row, [today, *results]),
        "",
        "## The rule, applied",
        "",
        "Fixed before the measurement:",
        "",
        *(f"{number}. {sentence}" for number, sentence in enumerate(RULE, 1)),
        "",
        "Each candidate:",
        "",
        *(f"- {reason}" for reason in reasons),
        "",
        f"**Chosen: {f'`{choice}`' if choice else 'none, the search stays on sections'}.**",
        "",
        "The sign test below says how often chance alone would give a difference at least this "
        "large, if a changed question were as likely to gain as to lose. For "
        f"{MORE} gained and none lost: p = {sign_test(MORE, 0):.2f}.",
    ]
    for name, search in candidates.items():
        lines += ["", f"## `{name}` against today's ranking", ""]
        lines += comparison(base, passages(search), cases)
    places = first_places(base, graded)
    wrong = [case for case in graded if not places[case.id][0]]
    lines += [
        "",
        f"## Questions whose document is wrong today ({len(wrong)})",
        "",
        "The first section of each ranking, and the first window in the windows' ranking that "
        "stands for it. `documents` takes only the document from the windows: no window there "
        "means that they chose the document, but none of them stands for that very section.",
        "",
    ]
    for case in wrong:
        lines += [
            f'- {case.id} "{case.question}", expected '
            f"{', '.join(case.expected_spans or case.expected_docs)}",
            f"  - today: {base(case.question, case.audience)[0].id}",
        ]
        for name, search in candidates.items():
            best = search(case.question, case.audience)[0]
            lines.append(f"  - `{name}`: {first_section(case, best)}")
    return "\n".join(lines) + "\n"


def main() -> None:
    if not run_windows.MEASURED:
        raise SystemExit(
            "windows have no vectors and scores: set `MEASURED` to True in "
            "rag/eval/run_windows.py, then `make embed`, then `make rerank`"
        )
    pack = active_pack()
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    scores = load_scores(pack.rerank_dir).scores
    probe, named = probe_questions(chunks), name_sections(cases, chunks)
    if hidden := [chunk.id for chunk, _ in probe if chunk.visibility != PUBLIC]:
        raise SystemExit(f"the probe asks as a client for internal passages: {hidden[:5]}")

    sections, today = searches(lexical, chunks, vectors, scores)
    windows = {size: load_windows(pack, size, vectors, scores) for size in SIZES}
    stages = {stage: {"sections": search} for stage, search in sections.items()}
    for size, search in windows.items():
        stages["BM25"][f"{size:,}"] = passages(search.bm25)
        stages["dense"][f"{size:,}"] = passages(search.dense)
        stages["hybrid"][f"{size:,}"] = passages(search.hybrid)
        stages["reranked"][f"{size:,}"] = passages(search.reranked)
    candidates = {way: section_search(way, today, windows[SIZE]) for way in WAYS}
    text = report(cases, probe, named, stages, candidates)
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-find-with-windows.md"
    write_report(out, text)
    print(text)
    print(out)


if __name__ == "__main__":
    main()
