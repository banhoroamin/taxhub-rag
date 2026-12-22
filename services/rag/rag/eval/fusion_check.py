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

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import mean

import numpy as np

from rag.domain import PUBLIC, VISIBLE_TO, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.metrics import collapse_to_documents
from rag.eval.probe_references import probe_questions, section_named
from rag.eval.retrieval import APP_CANDIDATES, score_case, span_metrics
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import CITED, PLAIN, hybrid_index
from rag.ingest.chunking import Chunk
from rag.retrieval.dense import DenseIndex

REPO_ROOT = Path(__file__).resolve().parents[4]
MARGIN = 3
EXACT_REF = "exact_ref"

type Search = Callable[[str, str, str], list[Chunk]]
"""Passages, best first, for the words BM25 reads, the question whose vector is used, and an
audience. The first two are the same, except where a question is reworded and has no vector."""


@dataclass(frozen=True)
class Result:
    name: str
    exact_ref: int
    """``exact_ref`` golden cases with the right document first."""
    probe_documents: int
    probe_sections: int
    """Probe questions with the right document, and the right Absatz, first."""
    paragraphs: int
    """Golden cases with an expected paragraph first."""
    mrr: float
    """Of the expected paragraphs."""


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


def name_sections(cases: Sequence[Case], chunks: Sequence[Chunk]) -> list[tuple[Case, str]]:
    """The golden questions about a statute, each naming its section and not the Absatz.

    An approximation: the reworded questions have no vector, so dense retrieval gets the original
    one. Shown in the report, not used by the rule: it was added after the rule was written.
    """
    by_id = {chunk.id: chunk for chunk in chunks}
    named = []
    for case in cases:
        if case.type != EXACT_REF:
            texts = [section_named(case.question, by_id[span]) for span in case.expected_spans]
            named += [(case, text) for text in texts if text][:1]
    return named


def measure(
    name: str,
    search: Search,
    cases: Sequence[Case],
    probe: Sequence[tuple[Chunk, str]],
    named: Sequence[tuple[Case, str]],
) -> tuple[Result, str]:
    """The numbers the rule needs, and the row of the report."""
    graded = [case for case in cases if case.has_relevant_docs]
    found = {case.id: search(case.question, case.question, case.audience) for case in graded}
    ids = {id: [chunk.id for chunk in chunks] for id, chunks in found.items()}
    documents = {c.id: score_case(c, collapse_to_documents(ids[c.id])) for c in graded}
    spans = [span_metrics(case, ids[case.id]) for case in graded if case.expected_spans]
    first = [(wanted, search(question, question, "client")[0]) for wanted, question in probe]
    result = Result(
        name,
        exact_ref=int(sum(documents[c.id]["Hit@1"] for c in graded if c.type == EXACT_REF)),
        probe_documents=sum(want.document_id == got.document_id for want, got in first),
        probe_sections=sum(want.id == got.id for want, got in first),
        paragraphs=int(sum(span["Hit@1"] for span in spans)),
        mrr=mean(span["MRR"] for span in spans),
    )
    sections = sum(
        search(text, case.question, case.audience)[0].id in case.expected_spans
        for case, text in named
    )
    chars = mean(sum(len(c.text) for c in found[case.id][:APP_CANDIDATES]) for case in graded)
    recall = mean(span["Recall@5"] for span in spans)
    row = (
        f"| `{name}` | {int(sum(m['Hit@1'] for m in documents.values()))} | {result.paragraphs} "
        f"| {result.mrr:.3f} | {recall:.3f} | {result.exact_ref} | {result.probe_documents} "
        f"| {result.probe_sections} | {sections} | {chars:,.0f} |"
    )
    return result, row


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

    reference, row = measure("bm25", bm25, cases, probe, named)
    rows = [row]
    rows += [measure(f"dense-{v}", dense(v), cases, probe, named)[1] for v in ("text", "header")]
    choice, reasons = None, list[str]()
    for candidates in (PLAIN, CITED):
        measured = [measure(name, hybrid(name), cases, probe, named) for name in candidates]
        rows += [row for _, row in measured]
        choice, said = choose([result for result, _ in measured], reference)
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
        *rows,
        "",
        "## The rule, applied",
        "",
        *(f"- {reason}" for reason in reasons),
        "",
        f"**Chosen: {f'`{choice}`' if choice else 'none'}.**",
    ]
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-hybrid-fusion.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
