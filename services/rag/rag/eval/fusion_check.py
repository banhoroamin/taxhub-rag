"""Pick one way of fusing BM25 and dense retrieval, by a rule written before the measurement.

The rule (docs/superpowers/specs/2026-12-22-hybrid-fusion-design.md):

1. No loss on references. The right document is first for as many ``exact_ref`` cases of the golden
   set as with BM25 (all of them today), and on the 168 generated questions of
   ``rag.eval.probe_references`` the right document and the right Absatz are first at least as
   often as with BM25.
2. Among those left, from the simplest: a later candidate replaces the current choice only if it
   puts the right paragraph first for at least 3 more golden questions, without a lower mean
   reciprocal rank (MRR) of the paragraphs. Fewer is noise, and noise is no reason for complexity.
3. If none is left, the same four are judged again with one more rule: a passage that matches a
   paragraph the question cites comes first (:func:`rag.retrieval.hybrid.citing`). The probe then
   says little, because BM25 decides its first places by construction; step 2 decides.
4. If none is left even then, none is chosen.

Usage:
    python -m rag.eval.fusion_check    # → eval/reports/<date>-hybrid-fusion.md
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path

import numpy as np

from rag.domain import PUBLIC, VISIBLE_TO, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import load_store
from rag.eval.dataset import load_cases
from rag.eval.measure import Result, Search, measure
from rag.eval.probe_references import EXACT_REF, name_sections, probe_questions
from rag.eval.report import write_report
from rag.eval.retrieval import APP_CANDIDATES
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import CITED, PLAIN, hybrid_index
from rag.ingest.chunking import Chunk
from rag.retrieval.dense import DenseIndex

REPO_ROOT = Path(__file__).resolve().parents[4]
MARGIN = 3


def choose(results: Sequence[Result], bm25: Result) -> tuple[str | None, list[str]]:
    """The candidate the rule picks, and a sentence per candidate. ``results`` from the simplest."""
    chosen: Result | None = None
    reasons = []
    for new in results:
        lost = [
            f"{what} {got} instead of {needed}"
            for what, got, needed in (
                ("exact references", new.exact_ref, bm25.exact_ref),
                ("probe documents", new.probe_documents, bm25.probe_documents),
                ("probe paragraphs", new.probe_sections, bm25.probe_sections),
            )
            if got < needed
        ]
        if lost:
            reasons.append(f"`{new.name}` is out: {', '.join(lost)}.")
        elif chosen is None:
            reasons.append(f"`{new.name}` loses no reference and is the simplest left.")
            chosen = new
        else:
            gain = new.paragraphs - chosen.paragraphs
            wins = gain >= MARGIN and new.mrr >= chosen.mrr
            reasons.append(
                f"`{new.name}` {'replaces' if wins else 'does not replace'} `{chosen.name}`: "
                f"{gain:+d} paragraphs first ({MARGIN} needed), MRR {new.mrr:.3f} against "
                f"{chosen.mrr:.3f}."
            )
            chosen = new if wins else chosen
    return (chosen.name if chosen else None), reasons


def table_row(result: Result) -> str:
    cells = (
        result.documents,
        result.paragraphs,
        f"{result.mrr:.3f}",
        f"{result.recall5:.3f}",
        result.exact_ref,
        result.probe_documents,
        result.probe_sections,
        result.named,
        f"{result.chars12:,.0f}",
    )
    return f"| `{result.name}` | {' | '.join(map(str, cells))} |"


def main() -> None:
    pack = active_pack()
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    probe = probe_questions(chunks)
    if hidden := [chunk.id for chunk, _ in probe if chunk.visibility != PUBLIC]:
        raise SystemExit(f"the probe asks as a client for internal passages: {hidden[:5]}")

    named = name_sections(cases, chunks)

    def bm25(words: str, _: str, audience: str) -> list[Chunk]:
        return [hit.chunk for hit in lexical.search(words, VISIBLE_TO[audience])]

    def dense(variant: str) -> Search:
        rows = [vector_of(vectors, embedded_text(c, variant), f"section {c.id}") for c in chunks]
        index = DenseIndex(chunks, np.array(rows))

        def search(_: str, question: str, audience: str) -> list[Chunk]:
            vector = vector_of(vectors, question, f"question {question!r}")
            return [hit.chunk for hit in index.search(vector, VISIBLE_TO[audience])]

        return search

    def hybrid(name: str) -> Search:
        index = hybrid_index(name, lexical, chunks, vectors)

        def search(words: str, question: str, audience: str) -> list[Chunk]:
            vector = vector_of(vectors, question, f"question {question!r}")
            return [hit.chunk for hit in index.search(words, vector, VISIBLE_TO[audience])]

        return search

    reference = measure("bm25", bm25, cases, probe, named)
    results = [reference]
    results += [measure(f"dense-{v}", dense(v), cases, probe, named) for v in ("text", "header")]
    choice, reasons = None, list[str]()
    for candidates in (PLAIN, CITED):
        measured = [measure(name, hybrid(name), cases, probe, named) for name in candidates]
        results += measured
        choice, said = choose(measured, reference)
        reasons += said
        if choice:
            break
        reasons.append("None of these is left.")

    graded = sum(case.has_relevant_docs for case in cases)
    exact = sum(case.type == EXACT_REF for case in cases)
    lines = [
        f"# Fusing BM25 and dense retrieval: {date.today().isoformat()}",
        "",
        f"{graded} golden questions, and {len(probe)} generated ones that ask for a paragraph by "
        "its number. Counts are questions with the right one first. Produced by "
        "`make eval-hybrid`.",
        "",
        f"Section named: {len(named)} golden questions about a statute with the paragraph added "
        'and the Absatz left out ("... (§ 19 UStG)"). BM25 reads the addition, dense retrieval '
        "gets the vector of the original question. Not part of the rule.",
        "",
        f"| | Document (of {graded}) | Paragraph (of {graded}) | Paragraph MRR | "
        f"Paragraph Recall@5 | `exact_ref` (of {exact}) | Probe document (of {len(probe)}) | "
        f"Probe paragraph (of {len(probe)}) | Section named, paragraph (of {len(named)}) | "
        f"Characters in top {APP_CANDIDATES} |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        *map(table_row, results),
        "",
        "## The rule, applied",
        "",
        *(f"- {reason}" for reason in reasons),
        "",
        f"**Chosen: {f'`{choice}`' if choice else 'none'}.**",
    ]
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-hybrid-fusion.md"
    write_report(out, "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
