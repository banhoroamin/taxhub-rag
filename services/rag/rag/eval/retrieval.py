"""Score a retrieval run against the golden dataset and write a markdown report.

A *run* is a JSON file produced by any retriever (TypeScript BM25 today, Python retrievers later):

    {"system": "bm25-ts", "description": "...", "corpus_version": "2026-12-03",
     "results": {"q001": [{"id": "UStG-19", "score": 3.2}, ...], ...}}

Result ids may be document ids or chunk ids ("UStG-19#abs3"); they are collapsed to documents.

Usage:
    python -m rag.eval.retrieval RUN.json [--dataset ...] [--corpus ...] [--out-dir ...]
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

from rag.domain import active_pack
from rag.eval.dataset import Case, load_cases, load_corpus_ids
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


@dataclass(frozen=True)
class Scored:
    case: Case
    ranking: list[str]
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
        ranking = collapse_to_documents([h["id"] for h in hits])
        top = float(hits[0]["score"]) if hits else 0.0
        if case.has_relevant_docs:
            graded.append(Scored(case, ranking, top, score_case(case, ranking)))
        else:
            refusals.append(Scored(case, ranking, top, {}))
    return graded, refusals


def _table(groups: dict[str, list[Scored]]) -> str:
    columns = ["n", "Hit@1", "Hit@3", "Recall@5", "MRR", "nDCG@10"]
    lines = ["| Slice | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for name, rows in groups.items():
        agg = aggregate(rows)
        cells = [str(len(rows))] + [f"{agg[c]:.3f}" for c in columns[1:]]
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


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
    run: dict[str, Any], graded: list[Scored], refusals: list[Scored], corpus_size: int
) -> str:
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
        f"- Corpus version: {run.get('corpus_version', 'unknown')} ({corpus_size} documents)",
        f"- Cases: {len(graded)} graded (with relevant documents), "
        f"{len(refusals)} refusal cases (no relevant documents, not graded here)",
        f"- Relevance level: document. Unreviewed cases: {unreviewed}",
        "",
        "## Overall",
        "",
        _table({"all": graded}),
        random_baseline(graded, corpus_size),
        "",
        "The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by "
        "chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.",
        "",
        "## By case type",
        "",
        _table(dict(sorted(by_type.items()))),
        "",
        "## By register",
        "",
        "`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.",
        "",
        _table(dict(sorted(by_register.items()))),
        "",
        "## By audience",
        "",
        "ADR 0006. Client cases are labelled with public passages only; staff cases may expect "
        "internal ones. The retriever does not filter by visibility yet, so an internal passage "
        "ranked first for a client case counts as a miss here.",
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


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("run", type=Path)
    parser.add_argument("--dataset", type=Path, default=active_pack().golden_set)
    parser.add_argument(
        "--corpus", type=Path, default=REPO_ROOT / "apps" / "web" / "data" / "corpus.json"
    )
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "reports")
    args = parser.parse_args(argv)

    corpus_ids = load_corpus_ids(args.corpus)
    cases = load_cases(args.dataset, known_doc_ids=corpus_ids)
    run = json.loads(args.run.read_text(encoding="utf-8"))
    graded, refusals = evaluate(cases, run)
    report = render_report(run, graded, refusals, corpus_size=len(corpus_ids))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / f"{date.today().isoformat()}-retrieval-{run['system']}.md"
    out.write_text(report, encoding="utf-8")
    print(report)
    print(f"Report written to {out}")


if __name__ == "__main__":
    main()
