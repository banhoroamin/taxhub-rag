"""Search with rewritten questions over the golden dataset, for ``rag.eval.retrieval``.

Writes ``rewrite-<technique>`` to ``eval/runs/``. Everything but the rewriting is today's best
ranking (``rag.eval.run_rerank``, ADR 0015): the same hybrid, the same reranker, which reads the
question as it was asked and never a rewrite. ``rag.eval.rewrite_check`` decides by a rule fixed in
advance.

Rewrites, vectors and scores were computed before (``make rewrite embed rerank``): no model is
needed here.

Usage:
    python -m rag.eval.run_rewrite [--out-dir ...]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rag.domain import VISIBLE_TO, DomainPack, active_pack
from rag.embed.inputs import embedded_text
from rag.embed.store import Vectors, load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.run_bm25 import build_index, corpus_fingerprint
from rag.eval.run_dense import vector_of
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, RerankedSearch
from rag.ingest.chunking import Chunk
from rag.rerank.inputs import STAGES, Pair
from rag.rerank.store import load_scores, score_of
from rag.retrieval.hybrid import HybridHit, HybridIndex
from rag.retrieval.rerank import DEPTH, rerank
from rag.retrieval.rewriting import ALL, combine
from rag.retrieval.tokenizer import Tokenizer
from rag.rewrite.inputs import MAINTAINED, TECHNIQUES, Request, load_prompts, usable
from rag.rewrite.store import Rewrite, Stored, load_rewrites, rewrite_of

REPO_ROOT = Path(__file__).resolve().parents[4]
TOP = 25
BASE = "header-header-averaged-cited"
"""Today's best ranking, which rewriting has to improve."""
TOP_STAGE = STAGES[CANDIDATES[BASE].stage]
READING = CANDIDATES[BASE].reading
HYDE = "hyde"


def is_rewritten(question: str, tokenizer: Tokenizer) -> bool:
    """A question that names a paragraph already speaks the language of the law, and the reference
    rule (ADR 0014) answers it: it is searched as it is."""
    return not tokenizer.references(question)


def search_texts(rewrite: Rewrite, tokenizer: Tokenizer) -> list[str]:
    """What is searched for a rewrite. Empty if the answer is unusable.

    A small model invents paragraph numbers, and BM25 would trust them: they are taken out. The
    made-up paragraph of HyDE keeps them, because only its meaning is compared.
    """
    texts = usable(rewrite.raw, rewrite.technique)
    if texts is None or rewrite.technique == HYDE:
        return texts or []
    left = [tokenizer.without_references(text).strip() for text in texts]
    return left if all(tokenizer.tokenize(text) for text in left) else []


@dataclass(frozen=True)
class Rewriting:
    """Everything a search with rewrites needs."""

    index: HybridIndex
    tokenizer: Tokenizer
    vectors: Vectors
    stored: Stored
    prompts: Mapping[str, str]

    def texts(self, technique: str, question: str) -> list[str]:
        """What is searched next to the question. Empty if it is searched alone."""
        if not is_rewritten(question, self.tokenizer):
            return []
        request = Request(technique, self.prompts[technique], question)
        return search_texts(rewrite_of(self.stored, request), self.tokenizer)

    def hits(self, technique: str, question: str, audience: str) -> list[HybridHit]:
        """The best passages of all searches together, for the reranker. Each search leaves out
        what the audience may not see before it ranks (ADR 0006)."""

        def search(words: str, meaning: str) -> list[HybridHit]:
            vector = vector_of(self.vectors, meaning, repr(meaning))
            return self.index.search(words, vector, VISIBLE_TO[audience], ALL)

        rewritten = [
            search(question if technique == HYDE else text, text)
            for text in self.texts(technique, question)
        ]
        return combine(search(question, question), rewritten)[:DEPTH]


def load_rewriting(pack: DomainPack, index: HybridIndex, vectors: Vectors) -> Rewriting:
    if set(MAINTAINED) != set(TECHNIQUES):
        raise SystemExit(
            "rewriting was measured and dropped (ADR 0016); its vectors and scores are not kept. "
            "To measure again: name every technique in MAINTAINED (rag/rewrite/inputs.py), then "
            "`make rewrite embed rerank`"
        )
    if pack.rewrite_dir is None or pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} needs [rewrite] and [tokenizer]")
    stored, prompts = load_rewrites(pack.rewrite_dir), load_prompts(pack.rewrite_dir)
    return Rewriting(index, Tokenizer(pack.tokenizer), vectors, stored, prompts)


def maintained_texts(pack: DomainPack, questions: Sequence[str]) -> list[str]:
    """What is searched for the rewrites of ``questions``: each text needs a vector. None
    for a pack without rewriting."""
    if not MAINTAINED or pack.rewrite_dir is None:
        return []
    if pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} needs [tokenizer]")
    stored, prompts = load_rewrites(pack.rewrite_dir), load_prompts(pack.rewrite_dir)
    tokenizer = Tokenizer(pack.tokenizer)
    return [
        text
        for technique in MAINTAINED
        for question in questions
        if is_rewritten(question, tokenizer)
        for text in search_texts(
            rewrite_of(stored, Request(technique, prompts[technique], question)), tokenizer
        )
    ]


def maintained_pairs(
    pack: DomainPack, chunks: Sequence[Chunk], asked: Sequence[tuple[str, str]]
) -> list[Pair]:
    """What the reranker reads after a search with rewrites, for each question and audience."""
    if not MAINTAINED or pack.rewrite_dir is None:
        return []
    if pack.embeddings_dir is None:
        raise SystemExit(f"pack {pack.name} has no [embeddings]")
    vectors = load_store(pack.embeddings_dir)
    index = hybrid_index(TOP_STAGE, build_index(pack)[0], chunks, vectors)
    rewriting = load_rewriting(pack, index, vectors)
    return [
        Pair(question, embedded_text(hit.chunk, READING))
        for technique in MAINTAINED
        for question, audience in asked
        if is_rewritten(question, rewriting.tokenizer)
        for hit in rewriting.hits(technique, question, audience)
    ]


def rewritten_search(
    technique: str, rewriting: Rewriting, scores: Mapping[str, float]
) -> RerankedSearch:
    def search(question: str, audience: str) -> list[Any]:
        hits = rewriting.hits(technique, question, audience)
        read = [Pair(question, embedded_text(hit.chunk, READING)) for hit in hits]
        return rerank(hits, [score_of(scores, pair) for pair in read], CANDIDATES[BASE].order)

    return search


def rewrite_run(
    technique: str, search: RerankedSearch, chunks: Sequence[Chunk], cases: Sequence[Case]
) -> dict[str, Any]:
    results = {
        case.id: [
            {"id": hit.chunk.id, "score": hit.score}
            for hit in search(case.question, case.audience)[:TOP]
        ]
        for case in cases
    }
    return {
        "system": f"rewrite-{technique}",
        "description": f"the question and its {technique} rewrite searched with "
        f"hybrid-{TOP_STAGE}, the best {DEPTH} together reordered as rerank-{BASE} "
        "(rag/retrieval/rewriting.py), each case searched as its audience",
        "corpus_version": corpus_fingerprint(chunks),
        "audience_filter": True,
        "results": results,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "eval" / "runs")
    args = parser.parse_args(argv)

    pack = active_pack()
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    scores = load_scores(pack.rerank_dir).scores
    rewriting = load_rewriting(pack, hybrid_index(TOP_STAGE, lexical, chunks, vectors), vectors)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for technique in TECHNIQUES:
        run = rewrite_run(technique, rewritten_search(technique, rewriting, scores), chunks, cases)
        out = args.out_dir / f"{run['system']}.json"
        out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{out.name}: {len(cases)} cases")


if __name__ == "__main__":
    main()
