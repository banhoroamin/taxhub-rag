"""Decide whether hand-written aliases retire from the search, by a rule written before measuring.

The rule is ``RULE`` below (docs/superpowers/specs/2026-12-31-alias-retirement-design.md), printed
in the report above what it decides. Today's best ranking is measured twice: ``with`` aliases, as it
is, and ``without``, on a BM25 that leaves them out (:mod:`rag.eval.run_aliases`). The golden set
favours aliases, so both are also asked fresh questions, whose author never saw one.

Usage:
    python -m rag.eval.aliases_check    # → eval/reports/<date>-alias-retirement.md
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from pathlib import Path

import numpy as np

from rag.domain import PUBLIC, VISIBLE_TO, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.measure import Result, Search, measure
from rag.eval.probe_references import name_sections, probe_questions
from rag.eval.report import write_report
from rag.eval.retrieval import APP_CANDIDATES
from rag.eval.rewrite_check import REFERENCES, lower, table_head, table_row
from rag.eval.run_aliases import bare_index, fresh_cases
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import CANDIDATES as HYBRIDS
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, reranked_search
from rag.eval.run_rewrite import BASE, TOP_STAGE
from rag.eval.windows_check import comparison, passages
from rag.ingest.chunking import Chunk
from rag.rerank.store import load_scores
from rag.retrieval.bm25 import ALIAS_WEIGHT, BM25Index
from rag.retrieval.dense import DenseIndex
from rag.retrieval.rerank import DEPTH
from rag.retrieval.tokenizer import Tokenizer

REPO_ROOT = Path(__file__).resolve().parents[4]
WITH, WITHOUT = "with", "without"
STAGES = ("BM25", "dense", "hybrid", "reranked")
SAME_AUTHOR = "q097"
"""From this golden case on, one session wrote both the questions and the aliases they need."""

MAY_LOSE = {"references": 1, "fresh": 1, "golden": 3}
"""By how much each number of a group may be lower without aliases."""
FOUND = {
    "documents": "documents first",
    "paragraphs": "paragraphs first",
    "found12": f"expected paragraphs in first {APP_CANDIDATES}",
}
"""The fields of ``Result`` the rule reads for questions, in words."""
RULE = (
    "References: none of the four reference counts is lower by more than "
    f"{MAY_LOSE['references']}.",
    "Fresh questions: the right document first, the right paragraph first, and the expected "
    f"paragraphs among the first {APP_CANDIDATES} are each lower by at most {MAY_LOSE['fresh']}.",
    f"Golden questions: the same three are each lower by at most {MAY_LOSE['golden']}.",
    "Otherwise aliases stay. They cost nothing when a question is answered, so doubt speaks for "
    "them.",
)
READINGS = {
    (True, True): "meaning does the work of aliases",
    (True, False): "the golden set may be flattering aliases; more fresh questions needed",
    (False, True): "the golden set hides what aliases do",
    (False, False): "aliases do work that dense retrieval and reranker do not",
}
"""What the design says of each outcome: do the fresh questions hold, do the golden ones? It was
written before the measurement, so the report quotes it and does not claim it."""

type Rankings = Mapping[str, Mapping[str, Search]]
"""``with`` and ``without``, each with a search for every stage."""


def lost(without: Result, with_: Result, allowed: int, names: Mapping[str, str]) -> list[str]:
    """In words, every number of ``names`` that is lower by more than ``allowed``."""
    too_much = {
        field: words
        for field, words in names.items()
        if getattr(with_, field) - getattr(without, field) > allowed
    }
    return lower(without, with_, **too_much)


def decide(golden: tuple[Result, Result], fresh: tuple[Result, Result]) -> tuple[bool, list[str]]:
    """Whether aliases retire; then a sentence per group with its numbers, and the design's reading
    of the outcome. Each pair is ``(with, without)``."""
    holds, sentences = {}, []
    for group, title, (with_, without), names in (
        ("references", "References", golden, REFERENCES),
        ("fresh", "Fresh questions", fresh, FOUND),
        ("golden", "Golden questions", golden, FOUND),
    ):
        allowed = MAY_LOSE[group]
        shown = {field: f"{words}:" for field, words in names.items()}  # "in first 12: 31"
        too_much = lost(without, with_, allowed, shown)
        numbers = ", ".join(
            f"{words} {getattr(with_, field)} → {getattr(without, field)}"
            for field, words in shown.items()
        )
        holds[group] = not too_much
        sentences.append(
            f"{title} {'fail' if too_much else 'hold'}: {numbers}. "
            f"Each may be lower by at most {allowed}."
            + (f" Lost too much: {'; '.join(too_much)}." if too_much else "")
        )
    retire = all(holds.values())
    if holds["fresh"] and holds["golden"] and not retire:
        sentences.append("The design has no reading for a loss on references alone.")
    else:
        reading = READINGS[holds["fresh"], holds["golden"]]
        sentences.append(
            f'What the design, written before the measurement, says of this outcome: "{reading}".'
        )
    return retire, sentences


def alias_only(case: Case, chunks: Sequence[Chunk], tokenizer: Tokenizer) -> bool:
    """Whether a word of the question stands in the aliases of an expected document and nowhere in
    that document's texts, titles and citations: BM25 can only match that word through an alias."""
    asked = set(tokenizer.tokenize(case.question))
    for document in case.expected_docs:
        sections = [chunk for chunk in chunks if chunk.document_id == document]
        aliases = {alias for chunk in sections for alias in chunk.aliases}
        written = {part for c in sections for part in (c.text, c.title, c.citation)}
        supplied = asked & {token for alias in aliases for token in tokenizer.tokenize(alias)}
        if supplied - {token for part in written for token in tokenizer.tokenize(part)}:
            return True
    return False


def searches(
    lexical: BM25Index, chunks: Sequence[Chunk], vectors: Vectors, scores: Mapping[str, float]
) -> dict[str, Search]:
    """Every stage of today's ranking, on the given BM25."""
    variant = HYBRIDS[TOP_STAGE][1]
    rows = [vector_of(vectors, embedded_text(c, variant), f"section {c.id}") for c in chunks]
    dense = DenseIndex(chunks, np.array(rows))
    hybrid = hybrid_index(TOP_STAGE, lexical, chunks, vectors)

    def bm25_search(question: str, audience: str) -> list[Chunk]:
        return [hit.chunk for hit in lexical.search(question, VISIBLE_TO[audience])]

    def dense_search(question: str, audience: str) -> list[Chunk]:
        vector = vector_of(vectors, question, f"question {question!r}")
        return [hit.chunk for hit in dense.search(vector, VISIBLE_TO[audience])]

    def hybrid_search(question: str, audience: str) -> list[Chunk]:
        vector = vector_of(vectors, question, f"question {question!r}")
        return [hit.chunk for hit in hybrid.search(question, vector, VISIBLE_TO[audience])]

    reranked = passages(reranked_search(CANDIDATES[BASE], hybrid, vectors, scores))
    found = (bm25_search, dense_search, hybrid_search, reranked)
    return dict(zip(STAGES, found, strict=True))


def shown_to_clients(rankings: Rankings, cases: Sequence[Case]) -> list[str]:
    """Internal passages that a client question has in a final ranking. There must be none."""
    return [
        f"{case.id} in `{name}`: {chunk.id}"
        for name, stages in rankings.items()
        for case in cases
        if case.audience == "client"
        for chunk in stages["reranked"](case.question, case.audience)
        if chunk.visibility != PUBLIC
    ]


def right_first(search: Search, cases: Sequence[Case]) -> tuple[int, int]:
    """Questions with the right document, and the right paragraph, first. BM25 finds nothing for a
    question that shares no word with the corpus, which counts as wrong."""
    best = [(case, chunk) for case in cases for chunk in search(case.question, case.audience)[:1]]
    return (
        sum(chunk.document_id in case.expected_docs for case, chunk in best),
        sum(chunk.id in case.expected_spans for case, chunk in best),
    )


def report(
    golden: Sequence[Case],
    fresh: Sequence[Case],
    probe: Sequence[tuple[Chunk, str]],
    named: Sequence[tuple[Case, str]],
    rankings: Rankings,
    only_alias: Callable[[Case], bool],
) -> str:
    """Measure everything and write it down. ``only_alias`` is :func:`alias_only` for a case."""
    final = {name: stages["reranked"] for name, stages in rankings.items()}
    on_golden, on_fresh = (
        (
            measure(WITH, final[WITH], cases, *references),
            measure(WITHOUT, final[WITHOUT], cases, *references),
        )
        for cases, references in ((golden, (probe, named)), (fresh, ((), ())))
    )
    retire, sentences = decide(on_golden, on_fresh)
    answerable = [case for case in golden if case.has_relevant_docs]
    sets = {
        "golden": answerable,
        f"golden before {SAME_AUTHOR}": [case for case in answerable if case.id < SAME_AUTHOR],
        f"golden from {SAME_AUTHOR} on": [case for case in answerable if case.id >= SAME_AUTHOR],
        "fresh": [case for case in fresh if case.has_relevant_docs],
    }
    lines = [
        f"# Can hand-written aliases retire? {date.today().isoformat()}",
        "",
        "Aliases are words written by hand into a document because people use them and the text "
        f"may not. `{WITH}`: today's ranking, `{BASE}`. BM25, which counts an alias {ALIAS_WEIGHT} "
        f"times, and dense retrieval are fused, and a reranker reorders the best {DEPTH}. "
        f"`{WITHOUT}`: the same on a BM25 that leaves aliases out of its scores and of its word "
        f"statistics; the reranker reads the best {DEPTH} found that way. Aliases were never "
        "embedded and the reranker never reads them, so nothing else differs. "
        f"{len(sets['golden'])} golden questions and {len(sets['fresh'])} fresh ones, whose author "
        "never saw an alias. References are asked for as well: "
        f"{len(probe)} generated questions that ask for a paragraph by its number, and "
        f"{len(named)} golden questions with the section named. Produced by `make eval-aliases`.",
        "",
        "## The stages",
        "",
        "Questions with the right document first, and with the right paragraph first; in brackets, "
        f"how many were asked. The golden set is also split at {SAME_AUTHOR}: from there on, one "
        "session wrote both the questions and the aliases.",
        "",
        f"| Questions | Stage | Document, `{WITH}` | `{WITHOUT}` | Paragraph, `{WITH}` | "
        f"`{WITHOUT}` |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for title, cases in sets.items():
        for stage in STAGES:
            documents, paragraphs = zip(
                *(right_first(rankings[name][stage], cases) for name in (WITH, WITHOUT)),
                strict=True,
            )
            counts = " | ".join(map(str, (*documents, *paragraphs)))
            lines.append(f"| {title} ({len(cases)}) | {stage} | {counts} |")
    lines += [
        "",
        "## Words that only an alias supplies",
        "",
        "Questions with a word that stands in the aliases of a right document and nowhere in its "
        "text, title or citation. Words are compared as BM25 compares them, by stem and by the "
        "parts of a compound.",
        "",
        *(
            f"- {title}: {sum(map(only_alias, cases))} of {len(cases)}"
            for title, cases in sets.items()
        ),
        "",
        "## The reranked rankings",
        "",
        "Counts are questions with the right one first, unless the column says otherwise.",
        "",
        "Golden questions and references:",
        "",
        *table_head(golden, probe, named),
        *map(table_row, on_golden),
        "",
        "Fresh questions:",
        "",
        *table_head(fresh, (), (), references=False),
        *(table_row(result, references=False) for result in on_fresh),
        "",
        "## The rule, applied",
        "",
        "Fixed before the fresh questions existed; how BM25 and the hybrid do on the golden set "
        f"was known. Aliases retire from the Python search if all of this holds, `{WITHOUT}` "
        f"against `{WITH}`:",
        "",
        *(f"{number}. {sentence}" for number, sentence in enumerate(RULE, 1)),
        "",
        f"Each number `{WITH}` → `{WITHOUT}`:",
        "",
        *(f"- {sentence}" for sentence in sentences),
        "",
        "**Aliases retire from the Python search.**" if retire else "**Aliases stay.**",
    ]
    for title, asked in (("Golden", golden), ("Fresh", fresh)):
        lines += [
            "",
            f"## {title} questions gained and lost",
            "",
            f"Gained: right first `{WITHOUT}` aliases and not `{WITH}` them. Lost: the other way "
            "round. The sign test says how often chance alone would give a difference at least "
            "this large, if a changed question were as likely to gain as to lose.",
            "",
            *comparison(final[WITH], final[WITHOUT], asked),
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    pack = active_pack()
    if pack.fresh_set is None:
        raise SystemExit(
            "no fresh questions: name `fresh_set` under [eval] in pack.toml once every case in it "
            "is reviewed, then `make embed rerank`"
        )
    fresh = fresh_cases(pack)
    if pack.embeddings_dir is None or pack.rerank_dir is None or pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings], [rerank] and [tokenizer]")
    lexical, chunks = build_index(pack)
    golden, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    scores, tokenizer = load_scores(pack.rerank_dir).scores, Tokenizer(pack.tokenizer)
    probe, named = probe_questions(chunks), name_sections(golden, chunks)
    if hidden := [chunk.id for chunk, _ in probe if chunk.visibility != PUBLIC]:
        raise SystemExit(f"the probe asks as a client for internal passages: {hidden[:5]}")
    rankings = {
        WITH: searches(lexical, chunks, vectors, scores),
        WITHOUT: searches(bare_index(pack, chunks), chunks, vectors, scores),
    }
    if leaks := shown_to_clients(rankings, [*golden, *fresh]):
        raise SystemExit(f"internal passages for client questions: {'; '.join(leaks[:5])}")
    text = report(
        golden, fresh, probe, named, rankings, lambda case: alias_only(case, chunks, tokenizer)
    )
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-alias-retirement.md"
    write_report(out, text)
    print(text)
    print(out)


if __name__ == "__main__":
    main()
