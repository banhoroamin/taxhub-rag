"""Score a retrieval run against the golden dataset and write a markdown report.

A *run* is a JSON file produced by any retriever (the app's TypeScript BM25, the Python retrievers):

    {"system": "bm25-ts", "description": "...", "corpus_version": "2026-12-03",
     "results": {"q001": [{"id": "UStG-19", "score": 3.2}, ...], ...}}

Result ids may be document ids or chunk ids ("UStG-19#abs3"). Document-level metrics collapse
them to documents, so runs with different chunking stay comparable. Section-level metrics compare
chunk ids with the golden set's ``expected_spans`` and exist only for runs that return sections.

A run whose passages are not the index's sections (fixed-size windows, parent passages) declares
them, so their length, visibility and the sections they contain can be measured:

    "passages": {"UStG-19#w2": {"chars": 1980, "visibility": "public",
                                "covers": ["UStG-19#abs2", "UStG-19#abs3"]}, ...}

A passage then counts as a span hit when it *contains* an expected section: the model would read
the paragraph the answer rests on. Read span numbers together with ``chars``: a passage that
covers more sections hits more often and costs more context.

A run with ``"audience_filter": true`` searched each case as its audience (ADR 0006).

Usage:
    python -m rag.eval.retrieval RUN.json [--baseline RUN.json] [--dataset ...] [--corpus ...]
        [--out-dir ...]
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import mean
from typing import Any

from rag.domain import INTERNAL, PUBLIC, active_pack
from rag.eval.dataset import Case, load_cases, load_chunk_ids, load_corpus_ids
from rag.eval.metrics import (
    collapse_to_documents,
    hit_at_k,
    ndcg_at_k,
    random_hit_at_k,
    recall_at_k,
    reciprocal_rank,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
KS = (1, 3, 5, 10)
APP_CANDIDATES = 12
"""How many retrieved passages the app sends to the model (KANDIDATEN in /api/ask)."""


@dataclass(frozen=True)
class Passage:
    document_id: str
    chars: int
    visibility: str
    covers: frozenset[str] = frozenset()
    """The index sections this passage contains (itself, for a section)."""


def load_passages(corpus_json: Path) -> dict[str, Passage]:
    """Every id a run may return, with its length and visibility.

    Chunk ids come from the index. Document ids are added too, as the whole document (the sum of
    its chunks; internal if any chunk is), so a document-level run is measured on the same scale.
    """
    data = json.loads(corpus_json.read_text(encoding="utf-8"))
    passages: dict[str, Passage] = {}
    chars: dict[str, int] = defaultdict(int)
    internal: set[str] = set()
    sections: dict[str, set[str]] = defaultdict(set)
    for chunk in data["chunks"]:
        doc = chunk["dokumentId"]
        passages[chunk["id"]] = Passage(
            doc, len(chunk["text"]), chunk["sichtbarkeit"], frozenset({chunk["id"]})
        )
        chars[doc] += len(chunk["text"])
        sections[doc].add(chunk["id"])
        if chunk["sichtbarkeit"] != PUBLIC:
            internal.add(doc)
    for doc, total in chars.items():
        passages.setdefault(
            doc,
            Passage(doc, total, INTERNAL if doc in internal else PUBLIC, frozenset(sections[doc])),
        )
    return passages


def with_run_passages(corpus: dict[str, Passage], run: dict[str, Any]) -> dict[str, Passage]:
    """The corpus's passages plus those a run declares (see the module docstring)."""
    declared = run.get("passages", {})
    unknown = {s for p in declared.values() for s in p["covers"]} - set(corpus)
    if unknown:
        raise SystemExit(f"run passages cover unknown sections: {sorted(unknown)[:5]}")
    return corpus | {
        pid: Passage(pid.split("#", 1)[0], p["chars"], p["visibility"], frozenset(p["covers"]))
        for pid, p in declared.items()
    }


@dataclass(frozen=True)
class Scored:
    case: Case
    ranking: list[str]
    """Documents, best first (the run's ids collapsed)."""
    passages: list[str]
    """The run's own ids, best first: chunk ids for a chunked run."""
    top_score: float
    metrics: dict[str, float]


def score_case(case: Case, ranking: list[str]) -> dict[str, float]:
    relevant = set(case.expected_docs)
    metrics = {f"Hit@{k}": hit_at_k(ranking, relevant, k) for k in KS}
    metrics.update({f"Recall@{k}": recall_at_k(ranking, relevant, k) for k in (5, 10)})
    metrics["MRR"] = reciprocal_rank(ranking, relevant)
    metrics["nDCG@10"] = ndcg_at_k(ranking, relevant, 10)
    return metrics


def aggregate(rows: list[Scored]) -> dict[str, float]:
    if not rows:
        return {}
    names = rows[0].metrics.keys()
    return {name: mean(row.metrics[name] for row in rows) for name in names}


def evaluate(cases: list[Case], run: dict[str, Any]) -> tuple[list[Scored], list[Scored]]:
    """Return (scored cases with relevant docs, refusal cases with their top score)."""
    results: dict[str, list[dict[str, Any]]] = run["results"]
    missing = [c.id for c in cases if c.id not in results]
    if missing:
        raise SystemExit(f"run is missing results for: {', '.join(missing)}")

    graded: list[Scored] = []
    refusals: list[Scored] = []
    for case in cases:
        hits = results[case.id]
        passages = [h["id"] for h in hits]
        ranking = collapse_to_documents(passages)
        top = float(hits[0]["score"]) if hits else 0.0
        if case.has_relevant_docs:
            graded.append(Scored(case, ranking, passages, top, score_case(case, ranking)))
        else:
            refusals.append(Scored(case, ranking, passages, top, {}))
    return graded, refusals


def is_filtered(run: dict[str, Any]) -> bool:
    """Was each case searched as its audience, so that a client never sees an internal passage?"""
    return bool(run.get("audience_filter", False))


def is_sectioned(run: dict[str, Any]) -> bool:
    """Does the run return sections ("UStG-19#abs3") or declared passages, rather than whole
    documents only?"""
    return "passages" in run or any(
        "#" in h["id"] for hits in run["results"].values() for h in hits
    )


def span_metrics(
    case: Case, passages: list[str], corpus: dict[str, Passage] | None = None
) -> dict[str, float]:
    """Did the retriever find the paragraph the answer rests on, not just the right statute?

    A passage finds an expected section when it is that section or contains it (``covers``).
    """
    relevant = set(case.expected_spans)
    found = [
        corpus[p].covers & relevant if corpus and p in corpus else {p} & relevant for p in passages
    ]
    first = next((i for i, hit in enumerate(found) if hit), None)
    return {
        "Hit@1": float(bool(found[:1] and found[0])),
        "Hit@3": float(any(found[:3])),
        "Recall@5": len(set().union(*found[:5])) / len(relevant) if relevant else 0.0,
        "MRR": 1.0 / (first + 1) if first is not None else 0.0,
    }


def headline(
    run: dict[str, Any], graded: list[Scored], refusals: list[Scored], corpus: dict[str, Passage]
) -> dict[str, float | None]:
    """The numbers that decide between two chunking strategies, in one row.

    - document level: is the right source found at all (comparable across chunkings);
    - section level: is the right paragraph found (None for a document-level run);
    - context: how much text the model has to read for it;
    - exposure: how often a client question pulls an internal passage into the candidates. Zero
      for a run that filters by audience (ADR 0006).
    """
    doc = aggregate(graded)
    with_spans = [r for r in graded if r.case.expected_spans]
    spans = (
        {
            k: mean(span_metrics(r.case, r.passages, corpus)[k] for r in with_spans)
            for k in ("Hit@1", "MRR", "Recall@5")
        }
        if is_sectioned(run) and with_spans
        else {}
    )

    def chars(rows: list[Scored], k: int) -> float:
        return mean(sum(corpus[p].chars for p in r.passages[:k]) for r in rows)

    clients = [r for r in graded + refusals if r.case.audience == "client"]

    def exposed(k: int) -> float:
        return (
            mean(any(corpus[p].visibility != PUBLIC for p in r.passages[:k]) for r in clients)
            if clients
            else 0.0
        )

    return {
        "Hit@1": doc["Hit@1"],
        "MRR": doc["MRR"],
        "Recall@5": doc["Recall@5"],
        "span Hit@1": spans.get("Hit@1"),
        "span MRR": spans.get("MRR"),
        "span Recall@5": spans.get("Recall@5"),
        "chars in top 5": chars(graded, 5),
        f"chars in top {APP_CANDIDATES}": chars(graded, APP_CANDIDATES),
        "client cases exposed@5": exposed(5),
        f"client cases exposed@{APP_CANDIDATES}": exposed(APP_CANDIDATES),
    }


def _cell(value: float | None, name: str) -> str:
    if value is None:
        return "—"
    return f"{value:,.0f}" if name.startswith("chars") else f"{value:.3f}"


def headline_table(columns: dict[str, dict[str, float | None]]) -> str:
    names = list(next(iter(columns.values())))
    lines = ["| | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for name in names:
        lines.append(
            f"| {name} | " + " | ".join(_cell(c[name], name) for c in columns.values()) + " |"
        )
    return "\n".join(lines)


def _table(groups: dict[str, list[Scored]]) -> str:
    columns = ["n", "Hit@1", "Hit@3", "Recall@5", "MRR", "nDCG@10"]
    lines = ["| Slice | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for name, rows in groups.items():
        agg = aggregate(rows)
        cells = [str(len(rows))] + [f"{agg[c]:.3f}" for c in columns[1:]]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def comparison_by_type(columns: dict[str, list[Scored]]) -> str:
    """Every run on every type of question, so that a gain on one cannot hide a loss on another."""
    by_type: dict[str, dict[str, list[Scored]]] = defaultdict(lambda: defaultdict(list))
    for name, rows in columns.items():
        for row in rows:
            by_type[row.case.type][name].append(row)
    names = [f"{name} {metric}" for name in columns for metric in ("Hit@1", "MRR")]
    lines = ["| Type | n | " + " | ".join(names) + " |", "|---" * (len(names) + 2) + "|"]
    for kind, runs in sorted(by_type.items()):
        size = len(next(iter(runs.values())))
        scores = [aggregate(runs[name]) for name in columns]
        cells = [f"{score[metric]:.3f}" for score in scores for metric in ("Hit@1", "MRR")]
        lines.append(f"| {kind} | {size} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def first_place_differences(a: tuple[str, list[Scored]], b: tuple[str, list[Scored]]) -> str:
    """The questions only one of two runs puts a right document first for. Many on both sides mean
    that the two find different things, and that combining them can help."""

    def only(one: tuple[str, list[Scored]], other: tuple[str, list[Scored]]) -> str:
        found = {row.case.id for row in other[1] if row.metrics["Hit@1"]}
        rows = [r for r in one[1] if r.metrics["Hit@1"] and r.case.id not in found]
        lines = [f"- {r.case.id} ({r.case.type}): {r.case.question}" for r in rows]
        return "\n".join([f"Only `{one[0]}` ({len(rows)}):", "", *(lines or ["- none"])])

    return only(a, b) + "\n\n" + only(b, a)


def threshold_analysis(graded: list[Scored], refusals: list[Scored]) -> str:
    """Show why a raw-score refusal threshold does not work (see CLAUDE.md, refusal gate)."""
    if not refusals or not graded:
        return "_Not enough cases for a threshold analysis._"
    worst_refusal = max(refusals, key=lambda r: r.top_score)
    blocked = [g for g in graded if g.top_score <= worst_refusal.top_score]
    return (
        f"Highest top-1 score among refusal cases: **{worst_refusal.top_score:.2f}** "
        f"({worst_refusal.case.id}: _{worst_refusal.case.question}_)\n\n"
        f"A score threshold strict enough to refuse every out-of-corpus question would also "
        f"refuse **{len(blocked)} of {len(graded)}** answerable questions "
        f"({len(blocked) / len(graded):.0%}). This is why refusal is decided by the model over "
        f"retrieved candidates and verified server-side, not by a score cutoff."
    )


def random_baseline(graded: list[Scored], corpus_size: int) -> str:
    """One table row: what a random ranking would score on the same cases."""
    cells = [
        mean(random_hit_at_k(corpus_size, len(r.case.expected_docs), k) for r in graded)
        for k in (1, 3)
    ]
    return f"| random ranking (expected) | {len(graded)} | {cells[0]:.3f} | {cells[1]:.3f} | | | |"


def render_report(
    run: dict[str, Any],
    graded: list[Scored],
    refusals: list[Scored],
    corpus: dict[str, Passage],
    baselines: list[tuple[dict[str, Any], list[Scored], list[Scored]]] | None = None,
) -> str:
    corpus_size = len({p.document_id for p in corpus.values()})
    chunk_count = sum(1 for key in corpus if "#" in key)
    by_type: dict[str, list[Scored]] = defaultdict(list)
    by_register: dict[str, list[Scored]] = defaultdict(list)
    by_audience: dict[str, list[Scored]] = defaultdict(list)
    for row in graded:
        by_type[row.case.type].append(row)
        by_register[row.case.register].append(row)
        by_audience[row.case.audience].append(row)

    misses = [row for row in graded if row.metrics["Hit@1"] == 0.0]
    miss_lines = [
        f"| {r.case.id} | {r.case.type} | {r.case.question} | {', '.join(r.case.expected_docs)} "
        f"| {', '.join(r.ranking[:3]) or '—'} |"
        for r in misses
    ]
    unreviewed = sum(1 for r in graded + refusals if not r.case.reviewed)

    parts = [
        f"# Retrieval eval — `{run['system']}`",
        "",
        f"- Date: {date.today().isoformat()}",
        f"- System: {run.get('description', run['system'])}",
        f"- Corpus version: {run.get('corpus_version', 'unknown')} ({corpus_size} documents, "
        f"{chunk_count} sections)",
        f"- Cases: {len(graded)} graded (with relevant documents), "
        f"{len(refusals)} refusal cases (no relevant documents, not graded here)",
        f"- Relevance: document level in the tables, section level in the span rows. "
        f"Unreviewed cases: {unreviewed}",
        "",
        "## Overall",
        "",
        _table({"all": graded}),
        random_baseline(graded, corpus_size),
        "",
        "The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by "
        "chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.",
        "",
        "## Sections, context and exposure",
        "",
        *_headline_section(run, graded, refusals, corpus, baselines or []),
        "## By case type",
        "",
        _table(dict(sorted(by_type.items()))),
        "",
        *_comparison_section(run, graded, baselines or []),
        "## By register",
        "",
        "`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.",
        "",
        _table(dict(sorted(by_register.items()))),
        "",
        "## By audience",
        "",
        "ADR 0006. Client cases are labelled with public passages only; staff cases may expect "
        "internal ones. "
        + (
            "Each case was searched as its audience: for a client case, only public passages "
            "compete."
            if is_filtered(run)
            else "This run does not filter by visibility, so an internal passage ranked first for "
            "a client case counts as a miss here."
        ),
        "",
        _table(dict(sorted(by_audience.items()))),
        "",
        "## Top-1 misses",
        "",
        "| Case | Type | Question | Expected | Retrieved top 3 |",
        "|---|---|---|---|---|",
        *(miss_lines or ["| — | | | | |"]),
        "",
        "## Can a score threshold refuse out-of-corpus questions?",
        "",
        threshold_analysis(graded, refusals),
        "",
    ]
    return "\n".join(parts)


def _comparison_section(
    run: dict[str, Any],
    graded: list[Scored],
    baselines: list[tuple[dict[str, Any], list[Scored], list[Scored]]],
) -> list[str]:
    if not baselines:
        return []
    runs = [(base["system"], rows) for base, rows, _ in baselines] + [(run["system"], graded)]
    return [
        "## Compared with the baselines",
        "",
        comparison_by_type({f"`{name}`": rows for name, rows in runs}),
        "",
        "A right document first for one of the two runs only:",
        "",
        first_place_differences(runs[0], runs[-1]),
        "",
    ]


def _headline_section(
    run: dict[str, Any],
    graded: list[Scored],
    refusals: list[Scored],
    corpus: dict[str, Passage],
    baselines: list[tuple[dict[str, Any], list[Scored], list[Scored]]],
) -> list[str]:
    columns: dict[str, dict[str, float | None]] = {}
    for base_run, base_graded, base_refusals in baselines:
        columns[f"`{base_run['system']}`"] = headline(
            base_run, base_graded, base_refusals, with_run_passages(corpus, base_run)
        )
    columns[f"`{run['system']}`"] = headline(run, graded, refusals, with_run_passages(corpus, run))
    return [
        headline_table(columns),
        "",
        "- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or "
        "handbook section the answer rests on); a run that returns whole documents has none.",
        f"- `chars` is the passage text in the top k, averaged over graded cases; the app sends "
        f"the top {APP_CANDIDATES} to the model.",
        "- `exposed` is the share of client cases (graded and refusal) with at least one internal "
        "passage in the top k. It must be zero for a run that filters by audience (ADR 0006). A "
        "whole document counts as internal if any of its sections is.",
        "",
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", type=Path, default=active_pack().golden_set)
    parser.add_argument(
        "--corpus", type=Path, default=REPO_ROOT / "apps" / "web" / "data" / "corpus.json"
    )
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "reports")
    parser.add_argument(
        "--baseline",
        type=Path,
        action="append",
        default=[],
        help="an earlier run to compare against, side by side (repeatable)",
    )
    args = parser.parse_args(argv)

    cases = load_cases(
        args.dataset,
        known_doc_ids=load_corpus_ids(args.corpus),
        known_span_ids=load_chunk_ids(args.corpus),
    )
    corpus = load_passages(args.corpus)
    run = json.loads(args.run.read_text(encoding="utf-8"))
    graded, refusals = evaluate(cases, run)
    baselines = []
    for path in args.baseline:
        base_run = json.loads(path.read_text(encoding="utf-8"))
        baselines.append((base_run, *evaluate(cases, base_run)))
    report = render_report(run, graded, refusals, with_run_passages(corpus, run), baselines)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{date.today().isoformat()}-retrieval-{run['system']}.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"Report written to {out}")


if __name__ == "__main__":
    main()
