"""Passages drawn by chance, and the folders from which other agents write and label questions.

Whoever has read the aliases uses their words in a question or avoids them: unfair either way.
So the questions come from agents that get a folder and nothing else. A folder holds the texts with
their citations and titles. It holds no alias, and no word on what the questions are for, because
knowing it would change them. It must lie outside the repository, where everything else is.

Usage:
    python -m rag.eval.fresh_sample draw --seed 1               # five passages of each document
    python -m rag.eval.fresh_sample passages <folder> <id> ...  # the chosen ones, to write from
    python -m rag.eval.fresh_sample corpus <folder>             # every passage, to label from
"""

from __future__ import annotations

import argparse
import random
from collections.abc import Sequence
from pathlib import Path

from rag.domain import PUBLIC, active_pack
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus

REPO_ROOT = Path(__file__).resolve().parents[4]
SHOWN = 5
"""Passages ``draw`` prints of each document: the first, and the next ones should it be skipped."""
BETWEEN = f"\n{'=' * 80}\n\n"
"""What separates two passages of a corpus file."""


def _by_document(chunks: Sequence[Chunk]) -> dict[str, list[Chunk]]:
    documents: dict[str, list[Chunk]] = {}
    for chunk in chunks:
        documents.setdefault(chunk.document_id, []).append(chunk)
    return documents


def drawn(chunks: Sequence[Chunk], seed: int) -> dict[str, list[Chunk]]:
    """The passages of each document in random order; a question is written for the first one.

    Chance picks, so that nobody picks passages the search is good or bad at. The rest of the order
    says which passage comes next if no reader could need the first. Internal passages are drawn
    only where a document has no public one: its question is then an employee's.
    """
    chance = random.Random(seed)
    draw = {}
    for document, passages in _by_document(chunks).items():
        allowed = [chunk for chunk in passages if chunk.visibility == PUBLIC] or passages
        draw[document] = chance.sample(allowed, len(allowed))
    return draw


def _create(folder: Path) -> None:
    """Make the folder, or stop before anything is written.

    Inside the repository its reader would find the aliases next to it, and nobody has checked what
    files that are already there say.
    """
    # samefile and not a comparison of names: macOS takes "/users" for "/Users".
    folder = folder.resolve()
    if any(place.exists() and place.samefile(REPO_ROOT) for place in (folder, *folder.parents)):
        raise SystemExit(f"{folder} is inside the repository")
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty")
    folder.mkdir(parents=True, exist_ok=True)


def write_passages(folder: Path, passages: Sequence[Chunk]) -> None:
    """One numbered file per passage, in the order given, with who asks about it but no id."""
    _create(folder)
    width = max(2, len(str(len(passages))))
    for number, chunk in enumerate(passages, 1):
        asker = "client" if chunk.visibility == PUBLIC else "staff"
        (folder / f"{number:0{width}}.txt").write_text(
            f"Citation: {chunk.citation}\nTitle: {chunk.title}\nAsked by: {asker}\n\n"
            f"{chunk.text}\n",
            encoding="utf-8",
        )


def write_corpus(folder: Path, chunks: Sequence[Chunk]) -> None:
    """One file per document, with the id of every passage: labels are given by id."""
    _create(folder)
    for document, passages in _by_document(chunks).items():
        entries = (
            f"Id: {chunk.id}\nCitation: {chunk.citation}\nTitle: {chunk.title}\n"
            f"Visibility: {chunk.visibility}\n\n{chunk.text}\n"
            for chunk in passages
        )
        (folder / f"{document}.txt").write_text(BETWEEN.join(entries), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    commands = parser.add_subparsers(dest="what", required=True)
    draw = commands.add_parser("draw")
    draw.add_argument("--seed", type=int, required=True)
    chosen = commands.add_parser("passages")
    chosen.add_argument("folder", type=Path)
    chosen.add_argument("ids", nargs="+", metavar="id")
    corpus = commands.add_parser("corpus")
    corpus.add_argument("folder", type=Path)
    args = parser.parse_args(argv)

    pack = active_pack()
    chunks = chunk_corpus(read_corpus(pack), pack)
    if args.what == "draw":
        for document, passages in drawn(chunks, args.seed).items():
            print(f"{document}: {len(passages)} to draw from")
            for i, chunk in enumerate(passages[:SHOWN], 1):
                print(f"{i}. {chunk.id}\n   {' '.join(chunk.text.split())}")
            print()
    elif args.what == "passages":
        by_id = {chunk.id: chunk for chunk in chunks}
        if unknown := [id for id in args.ids if id not in by_id]:
            raise SystemExit(f"no such passage: {', '.join(unknown)}")
        write_passages(args.folder, [by_id[id] for id in args.ids])
    else:
        write_corpus(args.folder, chunks)


if __name__ == "__main__":
    main()
