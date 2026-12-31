"""Decide whether references are followed, by a rule written before the measurement.

The rule (docs/superpowers/specs/2026-12-30-reference-graph-design.md). Every candidate gives 15
passages: the first 12 of today's ranking, up to 3 linked with its first 3, then the next ones. The
opponent is ``wider``, the first 15 of today's ranking: whoever adds three passages could also just
read three more.

1. No loss on ordinary questions: at least as many of the expected golden paragraphs among the 15.
2. Worth building: at least 3 more of the expected paragraphs of the linked questions, whose answer
   spans a reference, among the 15.
3. From the simplest: a later candidate replaces the current choice only with at least 3 more of
   the linked questions' paragraphs, and no fewer golden ones.
4. None left: retrieval stays as it is.

Usage:
    python -m rag.eval.graph_check    # → eval/reports/<date>-reference-graph.md
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from rag.domain import VISIBLE_TO, DomainPack, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.report import write_report
from rag.eval.run_bm25 import build_index
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES as RERANKED
from rag.eval.run_rerank import RerankedSearch, reranked_search
from rag.eval.run_rewrite import BASE, TOP_STAGE
from rag.ingest.chunking import Chunk
from rag.ingest.markdown import read_corpus
from rag.rerank.store import load_scores
from rag.retrieval.graph import (
    ADDED,
    BACKWARD,
    FORWARD,
    KEPT,
    SEEDS,
    Passage,
    ReferenceGraph,
    with_linked,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
CANDIDATES: Mapping[str, tuple[str, ...]] = {
    "forward": (FORWARD,),
    "backward": (BACKWARD,),
    "both": (FORWARD, BACKWARD),
}
"""From the simplest."""
MORE = 3
SHOWN = ("q025", "q027", "q028", "q058")
"""Questions with an expected paragraph that is not among the first 12, or late among them."""


@dataclass(frozen=True)
class Found:
    name: str
    golden: int
    """Expected paragraphs of the golden questions among the passages."""
    linked: int
    """The same for the linked questions."""
    chars: float
    """Characters per golden question."""


def choose(results: Sequence[Found], wider: Found) -> tuple[str | None, list[str]]:
    """The candidate the rule picks, and a sentence per candidate. ``results`` from the simplest."""
    chosen: Found | None = None
    reasons = []
    for new in results:
        gain = new.linked - wider.linked
        numbers = (
            f"{gain:+d} paragraphs of linked questions ({MORE} needed), "
            f"{new.golden - wider.golden:+d} golden ones (0 needed)"
        )
        if new.golden < wider.golden:
            also = " It helps linked questions and costs others." if gain >= MORE else ""
            reasons.append(f"`{new.name}` loses ordinary questions: {numbers}.{also}")
        elif gain < MORE:
            reasons.append(f"`{new.name}` is not worth building: {numbers}.")
        elif chosen is None:
            reasons.append(f"`{new.name}` passes and is the simplest left: {numbers}.")
            chosen = new
        else:
            more = new.linked - chosen.linked
            wins = more >= MORE and new.golden >= chosen.golden
            reasons.append(
                f"`{new.name}` {'replaces' if wins else 'does not replace'} `{chosen.name}`: "
                f"{more:+d} paragraphs of linked questions ({MORE} needed), "
                f"{new.golden - chosen.golden:+d} golden ones."
            )
            chosen = new if wins else chosen
    return (chosen.name if chosen else None), reasons


def accepted(cases: Sequence[Case]) -> None:
    """Stop unless the owner has reviewed every case: whoever builds the search wrote them."""
    if waiting := [case.id for case in cases if not case.reviewed]:
        raise SystemExit(f"not reviewed yet, so not measured: {', '.join(waiting)}")


@dataclass(frozen=True)
class Following:
    """Today's best ranking, and the graph to follow from it."""

    search: RerankedSearch
    graph: ReferenceGraph
    chunks: Mapping[str, Chunk]
    vectors: Vectors
    variant: str
    """What was embedded of each passage."""

    def ranking(self, question: str, audience: str) -> list[Chunk]:
        return [hit.chunk for hit in self.search(question, audience)]

    def passages(self, name: str, question: str, audience: str) -> list[Passage]:
        """What candidate ``name`` gives. Without a direction (``wider``), just the ranking."""
        return self.follow(name, self.ranking(question, audience), question, audience)

    def follow(
        self, name: str, ranking: Sequence[Chunk], question: str, audience: str
    ) -> list[Passage]:
        asked = self._vector(question)

        def similarity(chunk: Chunk) -> float:
            # The vectors have length 1, so this is the cosine similarity.
            return float(self._vector(embedded_text(chunk, self.variant)) @ asked)

        return with_linked(
            ranking,
            self.graph,
            CANDIDATES.get(name, ()),
            self.chunks,
            similarity,
            VISIBLE_TO[audience],
        )

    def _vector(self, text: str) -> NDArray[np.float32]:
        return vector_of(self.vectors, text, repr(text[:60]))


def load_following(pack: DomainPack) -> Following:
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    vectors, scores = load_store(pack.embeddings_dir), load_scores(pack.rerank_dir).scores
    index = hybrid_index(TOP_STAGE, lexical, chunks, vectors)
    return Following(
        reranked_search(RERANKED[BASE], index, vectors, scores),
        ReferenceGraph.build(read_corpus(pack), chunks, pack),
        {chunk.id: chunk for chunk in chunks},
        vectors,
        RERANKED[BASE].stage,
    )


type Results = Mapping[str, Mapping[str, Sequence[Passage]]]
"""Candidate → case → passages."""


def hits(case: Case, passages: Sequence[Passage]) -> set[str]:
    return set(case.expected_spans) & {passage.chunk.id for passage in passages}


def differences(name: str, results: Results, cases: Sequence[Case]) -> list[str]:
    """The expected paragraphs a candidate finds and ``wider`` does not, and the reverse."""
    gained, lost = [], []
    for case in cases:
        new, old = hits(case, results[name][case.id]), hits(case, results["wider"][case.id])
        gained += [f"{case.id} {span}" for span in sorted(new - old)]
        lost += [f"{case.id} {span}" for span in sorted(old - new)]
    return [
        f"- Gained ({len(gained)}): {', '.join(gained) or 'none'}",
        f"- Lost ({len(lost)}): {', '.join(lost) or 'none'}",
    ]


def graph_lines(graph: ReferenceGraph, chunks: Mapping[str, Chunk]) -> list[str]:
    """What was read from the corpus."""
    inside = sum(
        chunks[link.source].document_id == chunks[link.target].document_id for link in graph.links
    )
    left_out = ", ".join(f"{count} {why}" for why, count in graph.left_out.most_common())
    missing = ", ".join(f"{citation} ({n})" for citation, n in graph.missing.most_common(15))
    return [
        f"- {len(graph.links)} links between passages: {inside} within a document, "
        f"{len(graph.links) - inside} between two.",
        f"- {len(graph.whole)} references to a whole paragraph of several passages, not followed.",
        f"- {sum(graph.missing.values())} to {len(graph.missing)} documents or sections that are "
        f"not in the corpus. Most often, with the number of passages: {missing}.",
        f"- Not followed for another reason: {left_out}.",
    ]


def added_time(following: Following, cases: Sequence[Case]) -> tuple[float, float]:
    """Median and 95th percentile of following references for one question, in milliseconds."""
    taken = []
    for case in cases:
        ranking = following.ranking(case.question, case.audience)
        start = time.perf_counter()
        following.follow("both", ranking, case.question, case.audience)
        taken.append((time.perf_counter() - start) * 1000)
    return float(np.median(taken)), float(np.percentile(taken, 95))


def main() -> None:
    pack = active_pack()
    if pack.linked_set is None:
        raise SystemExit(
            "no linked questions: name `linked_set` under [eval] in pack.toml, then "
            "`make embed rerank`"
        )
    linked = load_cases(pack.linked_set)
    accepted(linked)
    following = load_following(pack)
    golden = [case for case in load_cases(pack.golden_set) if case.has_relevant_docs]
    results = {
        name: {c.id: following.passages(name, c.question, c.audience) for c in (*golden, *linked)}
        for name in ("wider", *CANDIDATES)
    }
    results["today"] = {id: passages[:KEPT] for id, passages in results["wider"].items()}

    def found(name: str) -> Found:
        of = results[name]
        characters = [sum(len(p.chunk.text) for p in of[case.id]) for case in golden]
        return Found(
            name,
            sum(len(hits(case, of[case.id])) for case in golden),
            sum(len(hits(case, of[case.id])) for case in linked),
            float(np.mean(characters)),
        )

    wider, candidates = found("wider"), [found(name) for name in CANDIDATES]
    choice, reasons = choose(candidates, wider)
    expected = [sum(len(case.expected_spans) for case in cases) for cases in (golden, linked)]
    median, p95 = added_time(following, golden)
    lines = [
        f"# Following references from the best passages: {date.today().isoformat()}",
        "",
        f"The first {KEPT} passages of today's ranking (`{BASE}`), then up to {ADDED} that its "
        f"first {SEEDS} refer to (`forward`), that refer to them (`backward`), or `both`; places "
        f"left over go to the next of the ranking. `wider` reads {KEPT + ADDED} without a graph, "
        f"`today` {KEPT}. {len(golden)} golden questions with {expected[0]} expected paragraphs, "
        f"{len(linked)} linked questions, whose answer spans a reference, with {expected[1]}. "
        "Produced by `make eval-graph`.",
        "",
        f"| | Golden paragraphs found (of {expected[0]}) | Linked paragraphs found "
        f"(of {expected[1]}) | Passages added for a link, golden / linked | Characters |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in (found("today"), wider, *candidates):
        added = Counter[str]()
        for kind, cases in (("golden", golden), ("linked", linked)):
            added[kind] = sum(p.link is not None for c in cases for p in results[row.name][c.id])
        lines.append(
            f"| `{row.name}` | {row.golden} | {row.linked} | {added['golden']} / "
            f"{added['linked']} | {row.chars:,.0f} |"
        )
    lines += [
        "",
        "## The rule, applied",
        "",
        *(f"- {reason}" for reason in reasons),
        "",
        f"**Chosen: {f'`{choice}`' if choice else 'none, retrieval stays as it is'}.**",
    ]
    for name in CANDIDATES:
        lines += ["", f"## `{name}` against `wider`", ""]
        lines += differences(name, results, [*golden, *linked])
    lines += ["", "## Added passages", ""]
    for case in (c for c in (*golden, *linked) if c.id in SHOWN or c in linked):
        lines.append(f'- {case.id} "{case.question}"')
        for passage in results["both"][case.id]:
            if passage.link:
                star = "**" if passage.chunk.id in case.expected_spans else ""
                verb = "cites it" if passage.direction == FORWARD else "is cited by it"
                other = passage.link.source if passage.direction == FORWARD else passage.link.target
                lines.append(
                    f"  - {star}{passage.chunk.id}{star}: {other} {verb} (“{passage.link.words}”)"
                )
    lines += [
        "",
        "## The graph",
        "",
        *graph_lines(following.graph, following.chunks),
        f"- Following it takes {median:.1f} ms per question, 95th percentile {p95:.1f} ms.",
    ]
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-reference-graph.md"
    write_report(out, "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
