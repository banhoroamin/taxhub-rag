"""Random samples of the reference graph, to be read against the texts.

A test shows that the shapes somebody thought of are read correctly. Only reading a random sample
shows how often the texts write something else.

Usage:
    python -m rag.eval.reference_sample links --seed 1       # 60 links, are they right?
    python -m rag.eval.reference_sample passages --seed 1    # 30 whole passages, what was missed?
"""

from __future__ import annotations

import argparse
import random

from rag.domain import active_pack
from rag.ingest.chunking import chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.retrieval.graph import ReferenceGraph

LINKS, PASSAGES = 60, 30
AROUND = 60
"""Characters shown before and after a reference."""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("what", choices=["links", "passages"])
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
    whole = dict[str, list[str]]()
    for id, citation in graph.whole:
        whole.setdefault(id, []).append(citation)
    for i, chunk in enumerate(chance.sample(chunks, PASSAGES), 1):
        print(f"{i}. {chunk.id}: links to {[link.target for link in graph.forward(chunk.id)]}")
        print(f"   whole: {whole.get(chunk.id, [])}\n   {' '.join(chunk.text.split())}\n")


if __name__ == "__main__":
    main()
