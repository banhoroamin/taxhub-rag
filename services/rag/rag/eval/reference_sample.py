"""Random samples of the reference graph, to be read against the texts.

A test shows that the shapes somebody thought of are read correctly. Only reading a random sample
shows how often the texts write something else.

Usage:
    python -m rag.eval.reference_sample links --seed 1       # 60 links, are they right?
    python -m rag.eval.reference_sample passages --seed 1    # 30 whole passages, what was missed?
    python -m rag.eval.reference_sample draw --seed 1        # links to write questions for
"""

from __future__ import annotations

import argparse
import random
from collections.abc import Mapping, Sequence

from rag.domain import PUBLIC, active_pack
from rag.eval.dataset import Case, load_cases
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.graph import Link, ReferenceGraph

LINKS, PASSAGES = 60, 30
DRAWN = 30
"""Links shown of each kind: enough to find six a client could ask about."""
AROUND = 60
"""Characters shown before and after a reference."""


def drawn(
    graph: ReferenceGraph, chunks: Mapping[str, Chunk], cases: Sequence[Case], seed: int
) -> tuple[list[Link], list[Link]]:
    """Links to write questions for, in random order: within a document, and between two.

    Chance picks them, so that nobody can pick the ones the graph is good at. Only public passages,
    each pair once, and none that a golden question expects together already.
    """
    known = [set(case.expected_spans) for case in cases]
    pairs: dict[frozenset[str], Link] = {}
    for link in graph.links:
        ends = frozenset((link.source, link.target))
        public = all(chunks[id].visibility == PUBLIC for id in ends)
        if public and not any(ends <= expected for expected in known):
            pairs.setdefault(ends, link)
    links = list(pairs.values())
    random.Random(seed).shuffle(links)

    def inside(link: Link) -> bool:
        return chunks[link.source].document_id == chunks[link.target].document_id

    return [k for k in links if inside(k)], [k for k in links if not inside(k)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("what", choices=["links", "passages", "draw"])
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    pack = active_pack()
    documents = read_corpus(pack)
    chunks = chunk_corpus(documents, pack)
    graph = ReferenceGraph.build(documents, chunks, pack)
    chance = random.Random(args.seed)
    if args.what == "links":
        texts = {chunk.id: " ".join(chunk.text.split()) for chunk in chunks}
        for i, link in enumerate(chance.sample(graph.links, LINKS), 1):
            before, words, after = texts[link.source].partition(link.words)
            print(f"{i}. {link.source} → {link.target}")
            print(f"   {before[-AROUND:]}[{words}]{after[:AROUND]}")
        return
    if args.what == "draw":
        kinds = drawn(graph, {c.id: c for c in chunks}, load_cases(pack.golden_set), args.seed)
        for name, links in zip(("within a document", "between two"), kinds, strict=True):
            print(f"{len(links)} {name}")
            for i, link in enumerate(links[:DRAWN], 1):
                print(f"{i}. {link.source} → {link.target} [{link.words}]")
        return
    whole = dict[str, list[str]]()
    for id, citation in graph.whole:
        whole.setdefault(id, []).append(citation)
    for i, chunk in enumerate(chance.sample(chunks, PASSAGES), 1):
        print(f"{i}. {chunk.id}: links to {[link.target for link in graph.forward(chunk.id)]}")
        print(f"   whole: {whole.get(chunk.id, [])}\n   {' '.join(chunk.text.split())}\n")


if __name__ == "__main__":
    main()
