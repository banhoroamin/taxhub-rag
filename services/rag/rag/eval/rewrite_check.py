"""Decide whether questions are rewritten before the search, by a rule written before measuring.

The rule (docs/superpowers/specs/2026-12-23-query-transformation-design.md). The reference is
today's best ranking, ``header-header-averaged-cited``, measured in the same run.

1. No loss on references: the counts of ``rag.eval.rerank_check`` are not lower.
2. Worth a language model before every search. Either the right paragraph first for at least 3 more
   questions, or at least 5 more of the expected paragraphs among the first 12, which the app sends.
   And none of these is lower: right paragraphs first, their MRR, expected paragraphs among the
   first 6 and among the first 12.
3. From the simplest: a later candidate replaces the current choice only with at least 3 more right
   paragraphs first, and an MRR that is not lower.
4. None left: questions are not rewritten.

Usage:
    python -m rag.eval.rewrite_check    # → eval/reports/<date>-query-rewriting.md
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from math import comb
from pathlib import Path

from rag.domain import PUBLIC, active_pack
from rag.embed.store import load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.measure import FEWER, Result, Search, first_places, measure
from rag.eval.probe_references import EXACT_REF, name_sections, probe_questions
from rag.eval.report import write_report
from rag.eval.rerank_check import changes
from rag.eval.retrieval import APP_CANDIDATES
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, RerankedSearch, reranked_search
from rag.eval.run_rewrite import (
    BASE,
    TOP_STAGE,
    Rewriting,
    is_rewritten,
    load_rewriting,
    rewritten_search,
)
from rag.ingest.chunking import Chunk
from rag.rerank.store import load_scores
from rag.retrieval.rerank import DEPTH
from rag.rewrite.inputs import TECHNIQUES, Request, usable
from rag.rewrite.store import rewrite_of

REPO_ROOT = Path(__file__).resolve().parents[4]
REFERENCES = {
    "exact_ref": "exact references",
    "probe_documents": "probe documents",
    "probe_sections": "probe paragraphs",
    "named": "section named",
}
"""The fields of ``Result`` that count references, in words."""
FIRST = 3
FOUND = 5
SHOWN = ("q001", "q025", "q027", "q050", "q058", "q059")
"""Two demo questions, and four whose right paragraph is not first today."""


def choose(results: Sequence[Result], today: Result) -> tuple[str | None, list[str]]:
    """The candidate the rule picks, and a sentence per candidate. ``results`` from the simplest."""
    chosen: Result | None = None
    reasons = []
    for new in results:
        lost = lower(new, today, **REFERENCES)
        worse = lower(
            new,
            today,
            paragraphs="paragraphs first",
            mrr="MRR",
            found6=f"among the first {FEWER}",
            found12=f"among the first {APP_CANDIDATES}",
        )
        first, found = new.paragraphs - today.paragraphs, new.found12 - today.found12
        gain = (
            f"{first:+d} paragraphs first ({FIRST} needed), {found:+d} among the first "
            f"{APP_CANDIDATES} (or {FOUND})"
        )
        if lost:
            reasons.append(f"`{new.name}` is out: {', '.join(lost)}.")
        elif worse:
            reasons.append(f"`{new.name}` makes something worse: {', '.join(worse)}; {gain}.")
        elif first < FIRST and found < FOUND:
            reasons.append(f"`{new.name}` is not worth a language model: {gain}.")
        elif chosen is None:
            reasons.append(f"`{new.name}` passes and is the simplest left: {gain}.")
            chosen = new
        else:
            more = new.paragraphs - chosen.paragraphs
            wins = more >= FIRST and new.mrr >= chosen.mrr
            reasons.append(
                f"`{new.name}` {'replaces' if wins else 'does not replace'} `{chosen.name}`: "
                f"{more:+d} paragraphs first ({FIRST} needed), MRR {new.mrr:.3f} against "
                f"{chosen.mrr:.3f}."
            )
            chosen = new if wins else chosen
    return (chosen.name if chosen else None), reasons


def lower(new: Result, today: Result, **names: str) -> list[str]:
    """In words, every number of ``names`` that is lower than today."""

    def shown(got: float, needed: float) -> str:
        if not isinstance(got, float):
            return f"{got} instead of {needed}"
        decimals = 3
        while f"{got:.{decimals}f}" == f"{needed:.{decimals}f}":  # they differ, so it ends
            decimals += 1
        return f"{got:.{decimals}f} instead of {needed:.{decimals}f}"

    return [
        f"{what} {shown(getattr(new, field), getattr(today, field))}"
        for field, what in names.items()
        if getattr(new, field) < getattr(today, field)
    ]


def sign_test(gained: int, lost: int) -> float:
    """How often chance alone would give a difference at least this large, if a changed question
    were as likely to gain as to lose."""
    changed = gained + lost
    tail = sum(comb(changed, k) for k in range(min(gained, lost) + 1)) / 2**changed
    return float(min(1.0, 2 * tail))


def table_head(
    cases: Sequence[Case],
    probe: Sequence[tuple[Chunk, str]],
    named: Sequence[tuple[Case, str]],
    *,
    references: bool = True,
) -> list[str]:
    """The columns of :func:`table_row`, with the number of questions or paragraphs in each."""
    graded = [case for case in cases if case.has_relevant_docs]
    expected = sum(len(case.expected_spans) for case in graded)
    exact = sum(case.type == EXACT_REF for case in cases)
    counted = (
        f"`exact_ref` (of {exact}) | Probe document (of {len(probe)}) | "
        f"Probe paragraph (of {len(probe)}) | Section named, paragraph (of {len(named)}) | "
    )
    return [
        f"| | Document (of {len(graded)}) | Paragraph (of {len(graded)}) | Paragraph MRR | "
        f"Expected paragraphs in first {FEWER} (of {expected}) | in first {APP_CANDIDATES} | "
        f"{counted if references else ''}"
        f"Characters in {FEWER} | in {APP_CANDIDATES} |",
        "|---" + "|---:" * (11 if references else 7) + "|",
    ]


def table_row(result: Result, *, references: bool = True) -> str:
    """``references=False`` leaves out the four counts of a set that was asked for none."""
    counted = (result.exact_ref, result.probe_documents, result.probe_sections, result.named)
    cells = (
        result.documents,
        result.paragraphs,
        f"{result.mrr:.3f}",
        result.found6,
        result.found12,
        *(counted if references else ()),
        f"{result.chars6:,.0f}",
        f"{result.chars12:,.0f}",
    )
    return f"| `{result.name}` | {' | '.join(map(str, cells))} |"


def answers(rewriting: Rewriting, questions: Sequence[str]) -> list[str]:
    """How good the model's answers were, one table row per technique."""
    rows = []
    for technique in TECHNIQUES:
        unusable = invented = 0
        for question in questions:
            request = Request(technique, rewriting.prompts[technique], question)
            texts = usable(rewrite_of(rewriting.stored, request).raw, technique) or []
            unusable += not rewriting.texts(technique, question)
            invented += any(rewriting.tokenizer.references(text) for text in texts)
        timing = rewriting.stored.timing.get(technique)
        time = f"{timing.median_ms:,.0f} ms | {timing.p95_ms:,.0f} ms" if timing else "- | -"
        rows.append(f"| `{technique}` | {unusable} | {invented} | {time} |")
    return rows


def main() -> None:
    pack = active_pack()
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    scores = load_scores(pack.rerank_dir).scores
    probe, named = probe_questions(chunks), name_sections(cases, chunks)
    if hidden := [chunk.id for chunk, _ in probe if chunk.visibility != PUBLIC]:
        raise SystemExit(f"the probe asks as a client for internal passages: {hidden[:5]}")
    index = hybrid_index(TOP_STAGE, lexical, chunks, vectors)
    rewriting = load_rewriting(pack, index, vectors)
    if rewriting.stored.model is None:
        raise SystemExit("there are no rewrites yet: run `make rewrite`")

    def passages(search: RerankedSearch) -> Search:
        def found(question: str, audience: str) -> list[Chunk]:
            return [hit.chunk for hit in search(question, audience)]

        return found

    base = passages(reranked_search(CANDIDATES[BASE], index, vectors, scores))
    searches = {name: passages(rewritten_search(name, rewriting, scores)) for name in TECHNIQUES}
    today = measure(BASE, base, cases, probe, named)
    results = [measure(name, search, cases, probe, named) for name, search in searches.items()]
    choice, reasons = choose(results, today)

    graded = [case for case in cases if case.has_relevant_docs]
    expected = sum(len(case.expected_spans) for case in graded)
    questions = [c.question for c in cases if is_rewritten(c.question, rewriting.tokenizer)]
    device = next((t.device for t in rewriting.stored.timing.values()), "not measured")
    lines = [
        f"# Rewriting the question before the search: {date.today().isoformat()}",
        "",
        f"`{rewriting.stored.model.name}` rewrites the question in three ways; the question itself "
        "is always searched too and counts for half. `legal`: in the words of the law. `hyde`: a "
        "made-up paragraph that would answer it, compared by meaning only. `multi`: asked in three "
        f"other ways. The best {DEPTH} passages together go to the reranker, which reads the "
        f"original question. {len(graded)} golden questions with {expected} expected paragraphs; "
        f"{len(probe)} generated questions that ask for a paragraph by its number and {len(named)} "
        "with the section named are not rewritten. Counts are questions with the right one first, "
        "unless the column says otherwise. Produced by `make eval-rewrite`.",
        "",
        *table_head(cases, probe, named),
        *map(table_row, [today, *results]),
        "",
        "## The rule, applied",
        "",
        *(f"- {reason}" for reason in reasons),
        "",
        f"**Chosen: {f'`{choice}`' if choice else 'none, questions are not rewritten'}.**",
    ]
    old = first_places(base, cases)
    for name, search in searches.items():
        new = first_places(search, cases)
        gained = sum(new[id][1] and not old[id][1] for id in new)
        lost = sum(old[id][1] and not new[id][1] for id in new)
        lines += [
            "",
            f"## `{name}` against today's ranking",
            "",
            *changes(old, new),
            f"- Sign test for the paragraph: p = {sign_test(gained, lost):.2f}",
        ]
    lines += [
        "",
        "## The model's answers",
        "",
        f"{len(questions)} questions, {device}, one at a time. An unusable answer leaves the "
        "question's own search as it is. Paragraph numbers the model added are taken out before "
        "words are searched.",
        "",
        "| | Unusable | With paragraph numbers | Median | 95th percentile |",
        "|---|---:|---:|---:|---:|",
        *answers(rewriting, questions),
        "",
        "What was searched for some questions:",
    ]
    for case in (case for case in cases if case.id in SHOWN):
        lines += ["", f'- {case.id} "{case.question}"']
        for name in TECHNIQUES:
            texts = [text.replace("\n", " ") for text in rewriting.texts(name, case.question)]
            lines.append(f"  - `{name}`: {' / '.join(texts) or 'unusable'}")
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-query-rewriting.md"
    write_report(out, "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
