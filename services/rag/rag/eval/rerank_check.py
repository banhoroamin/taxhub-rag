"""Decide whether and how to rerank the hybrid, by a rule written before the measurement.

The rule (docs/superpowers/specs/2026-12-22-reranker-design.md). The reference is today's hybrid,
``scores-text-cited``, measured in the same run.

1. No loss on references. At least as many right ones first as the hybrid: the document of the
   ``exact_ref`` golden cases, document and Absatz of the 168 generated questions, and the paragraph
   of the golden questions with the section named and the Absatz left out ("... (§ 19 UStG)").
2. Worth a second model. The right paragraph first for at least 3 more golden questions than the
   hybrid; neither the MRR of the paragraphs nor their share among the first 6 is lower.
3. Among those left, from the simplest: a later candidate replaces the current choice only with at
   least 3 more right paragraphs first, and an MRR that is not lower.
4. None left: the same four with the reference rule, then the same four with the averaged score and
   the reference rule. Still none: the hybrid stays as it is.

Usage:
    python -m rag.eval.rerank_check    # → eval/reports/<date>-reranker.md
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
from rag.eval.measure import FEWER, Result, Search, first_places, measure
from rag.eval.probe_references import EXACT_REF, name_sections, probe_questions
from rag.eval.report import write_report
from rag.eval.retrieval import APP_CANDIDATES
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import AVERAGED, CANDIDATES, CITED, PLAIN, reranked_search
from rag.ingest.chunking import Chunk
from rag.rerank.inputs import MODEL, STAGES
from rag.rerank.store import load_scores
from rag.retrieval.dense import DenseIndex
from rag.retrieval.rerank import DEPTH

REPO_ROOT = Path(__file__).resolve().parents[4]
MARGIN = 3
SHOWN = ("q001", "q050", "q026", "q027")
"""The two demo questions with an answer, and two questions the hybrid does not solve."""


def choose(results: Sequence[Result], hybrid: Result) -> tuple[str | None, list[str]]:
    """The candidate the rule picks, and a sentence per candidate. ``results`` from the simplest."""
    chosen: Result | None = None
    reasons = []
    for new in results:
        lost = [
            f"{what} {got} instead of {needed}"
            for what, got, needed in (
                ("exact references", new.exact_ref, hybrid.exact_ref),
                ("probe documents", new.probe_documents, hybrid.probe_documents),
                ("probe paragraphs", new.probe_sections, hybrid.probe_sections),
                ("section named", new.named, hybrid.named),
            )
            if got < needed
        ]
        gain = new.paragraphs - hybrid.paragraphs
        numbers = (
            f"{gain:+d} paragraphs first ({MARGIN} needed), MRR {new.mrr:.3f} against "
            f"{hybrid.mrr:.3f}, among the first {FEWER} {new.recall6:.3f} against "
            f"{hybrid.recall6:.3f}"
        )
        if lost:
            reasons.append(f"`{new.name}` is out: {', '.join(lost)}.")
        elif gain < MARGIN or new.mrr < hybrid.mrr or new.recall6 < hybrid.recall6:
            reasons.append(f"`{new.name}` is not worth a second model: {numbers}.")
        elif chosen is None:
            reasons.append(f"`{new.name}` passes and is the simplest left: {numbers}.")
            chosen = new
        else:
            more = new.paragraphs - chosen.paragraphs
            wins = more >= MARGIN and new.mrr >= chosen.mrr
            reasons.append(
                f"`{new.name}` {'replaces' if wins else 'does not replace'} `{chosen.name}`: "
                f"{more:+d} paragraphs first ({MARGIN} needed), MRR {new.mrr:.3f} against "
                f"{chosen.mrr:.3f}."
            )
            chosen = new if wins else chosen
    return (chosen.name if chosen else None), reasons


def table_row(result: Result) -> str:
    cells = (
        result.documents,
        result.paragraphs,
        f"{result.mrr:.3f}",
        f"{result.recall6:.3f}",
        f"{result.recall12:.3f}",
        result.exact_ref,
        result.probe_documents,
        result.probe_sections,
        result.named,
        f"{result.chars6:,.0f}",
        f"{result.chars12:,.0f}",
    )
    return f"| `{result.name}` | {' | '.join(map(str, cells))} |"


def changes(old: dict[str, tuple[bool, bool]], new: dict[str, tuple[bool, bool]]) -> list[str]:
    """Which questions gained or lost the right document and the right paragraph in first place."""
    lines = []
    for i, what in enumerate(("Document", "Paragraph")):
        gained = [id for id in new if new[id][i] and not old[id][i]]
        lost = [id for id in new if old[id][i] and not new[id][i]]
        for label, found in (("gained", gained), ("lost", lost)):
            lines.append(f"- {what} {label} ({len(found)}): {', '.join(found) or 'none'}")
    return lines


def main() -> None:
    pack = active_pack()
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    stored = load_scores(pack.rerank_dir)
    probe, named = probe_questions(chunks), name_sections(cases, chunks)
    if hidden := [chunk.id for chunk, _ in probe if chunk.visibility != PUBLIC]:
        raise SystemExit(f"the probe asks as a client for internal passages: {hidden[:5]}")

    dense_rows = [vector_of(vectors, embedded_text(c, "text"), f"section {c.id}") for c in chunks]
    dense_index = DenseIndex(chunks, np.array(dense_rows))
    hybrids = {
        stage: hybrid_index(name, lexical, chunks, vectors) for stage, name in STAGES.items()
    }

    def bm25(question: str, audience: str) -> list[Chunk]:
        return [hit.chunk for hit in lexical.search(question, VISIBLE_TO[audience])]

    def dense(question: str, audience: str) -> list[Chunk]:
        vector = vector_of(vectors, question, f"question {question!r}")
        return [hit.chunk for hit in dense_index.search(vector, VISIBLE_TO[audience])]

    def hybrid(stage: str) -> Search:
        def search(question: str, audience: str) -> list[Chunk]:
            vector = vector_of(vectors, question, f"question {question!r}")
            hits = hybrids[stage].search(question, vector, VISIBLE_TO[audience], DEPTH)
            return [hit.chunk for hit in hits]

        return search

    def reranked(name: str) -> Search:
        candidate = CANDIDATES[name]
        search = reranked_search(candidate, hybrids[candidate.stage], vectors, stored.scores)
        return lambda question, audience: [hit.chunk for hit in search(question, audience)]

    def result(name: str, search: Search) -> Result:
        return measure(name, search, cases, probe, named)

    reference = result(f"hybrid-{STAGES['text']}", hybrid("text"))
    results = [
        result("bm25", bm25),
        result("dense-text", dense),
        result(f"hybrid-{STAGES['header']}", hybrid("header")),
        reference,
    ]
    choice, reasons = None, list[str]()
    for group in (PLAIN, CITED, AVERAGED):
        measured = [result(name, reranked(name)) for name in group]
        results += measured
        choice, said = choose(measured, reference)
        reasons += said
        if choice:
            break
        reasons.append("None of these is left.")

    graded = sum(case.has_relevant_docs for case in cases)
    exact = sum(case.type == EXACT_REF for case in cases)
    lines = [
        f"# Reranking the hybrid's best {DEPTH}: {date.today().isoformat()}",
        "",
        f"`{MODEL}` reads the question together with each of the best {DEPTH} passages. Candidates "
        "are named after what was embedded for the hybrid, then after what the reranker reads. "
        f"{graded} golden questions; {len(probe)} generated ones that ask for a paragraph by its "
        f"number; {len(named)} golden questions about a statute with the section named and the "
        'Absatz left out ("... (§ 19 UStG)"). Counts are questions with the right one first. '
        "Produced by `make eval-rerank`.",
        "",
        f"| | Document (of {graded}) | Paragraph (of {graded}) | Paragraph MRR | "
        f"Paragraphs in first {FEWER} | in first {APP_CANDIDATES} | `exact_ref` (of {exact}) | "
        f"Probe document (of {len(probe)}) | Probe paragraph (of {len(probe)}) | "
        f"Section named, paragraph (of {len(named)}) | Characters in {FEWER} | "
        f"in {APP_CANDIDATES} |",
        "|---" + "|---:" * 11 + "|",
        *map(table_row, results),
        "",
        "## The rule, applied",
        "",
        *(f"- {reason}" for reason in reasons),
        "",
        f"**Chosen: {f'`{choice}`' if choice else 'none, the hybrid stays as it is'}.**",
    ]
    if choice:
        old, new = first_places(hybrid("text"), cases), first_places(reranked(choice), cases)
        lines += ["", f"## `{choice}` against the hybrid", "", *changes(old, new)]
        candidate = CANDIDATES[choice]
        search = reranked_search(candidate, hybrids[candidate.stage], vectors, stored.scores)
        lines += ["", "First four passages, with the reranker's score and the place before:", ""]
        for case in (case for case in cases if case.id in SHOWN):
            passages = ", ".join(
                f"{'**' if hit.chunk.id in case.expected_spans else ''}{hit.chunk.id}"
                f"{'**' if hit.chunk.id in case.expected_spans else ''} "
                f"({hit.score:.1f}, was {hit.place})"
                for hit in search(case.question, case.audience)[:4]
            )
            lines.append(f'- {case.id} "{case.question}": {passages}')
    if stored.timing:
        t = stored.timing
        lines += [
            "",
            "## Time",
            "",
            f"One question with its {t.passages} passages on the compute machine ({t.device}), "
            f"measured on {t.questions} questions: median {t.median_ms:.0f} ms, 95th percentile "
            f"{t.p95_ms:.0f} ms. Without the network and without the hybrid search.",
        ]
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-reranker.md"
    write_report(out, "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
