"""Read a corpus directory of Markdown/text files with a front-matter header.

A source file looks like this::

    ---
    id: UStG-19
    tier: gesetz
    titel: Besteuerung der Kleinunternehmer
    ...
    ---
    (1) 1Ein von einem ... Unternehmer bewirkter Umsatz ...

The rules deliberately match ``apps/web/scripts/ingest.ts`` line for line, so that both sides
read the corpus the same way; ``tests/test_ingest_parity.py`` checks it on the real corpus. Change
one, change the other, until the TypeScript ingestion is retired.
"""

from __future__ import annotations

import re
from pathlib import Path

from rag.domain import REQUIRED_FIELDS, DomainPack
from rag.ingest.document import Document

SOURCE_SUFFIXES = (".md", ".txt", ".pdf")
MIN_TEXT_CHARS = 50

# "---", header lines, "---", then the body. Same pattern as the TypeScript reader; \Z because
# Python's $ would also match before a final newline.
_FRONT_MATTER = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)\Z", re.DOTALL)


class CorpusError(ValueError):
    pass


def parse_front_matter(content: str, source: str) -> tuple[dict[str, str], str]:
    """Split a file into its header (``key: value`` lines) and its stripped body.

    Blank lines and ``#`` comments in the header are ignored; a line without ``:`` is skipped;
    only the first ``:`` separates key from value, so URLs survive.
    """
    match = _FRONT_MATTER.match(content)
    if match is None:
        raise CorpusError(f'{source}: no front-matter block; the file must start with "---"')
    header: dict[str, str] = {}
    for line in re.split(r"\r?\n", match.group(1)):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, value = line.partition(":")
        if sep:
            header[key.strip()] = value.strip()
    return header, match.group(2).strip()


def is_source_file(path: Path) -> bool:
    """README files document the corpus, and a leading underscore parks a draft."""
    return (
        path.is_file()
        and path.suffix.lower() in SOURCE_SUFFIXES
        and path.name.lower() != "readme.md"
        and not path.name.startswith("_")
    )


def document_from_file(path: Path, pack: DomainPack) -> Document:
    if path.suffix.lower() == ".pdf":
        # The TypeScript ingest can read PDFs through an optional package; no PDF is in the
        # corpus yet. The Python PDF parser comes with the parsers task of Phase 1.
        raise CorpusError(f"{path.name}: PDF sources are not supported by the Python reader yet")

    header, text = parse_front_matter(path.read_text(encoding="utf-8"), path.name)
    key = pack.field_names

    for field in REQUIRED_FIELDS:
        if not header.get(key[field]):
            raise CorpusError(f'{path.name}: required field "{key[field]}" missing')
    tier = header[key["tier"]]
    if tier not in pack.tiers:
        raise CorpusError(f'{path.name}: tier "{tier}" is not one of {", ".join(pack.tiers)}')
    if len(text) < MIN_TEXT_CHARS:
        raise CorpusError(f"{path.name}: text too short ({len(text)} characters)")

    raw_aliases = header.get(key["aliases"], "").split(pack.alias_separator)
    return Document(
        id=header[key["id"]],
        tier=tier,
        work=header[key["work"]],
        citation=header[key["citation"]],
        title=header[key["title"]],
        source_url=header[key["source_url"]],
        version=header.get(key["version"]) or None,
        aliases=tuple(a.strip() for a in raw_aliases if a.strip()),
        text=text,
        path=path,
    )


def read_corpus(pack: DomainPack) -> list[Document]:
    """Every source document of the pack, validated, in file-name order."""
    if not pack.corpus_dir.is_dir():
        raise CorpusError(f"{pack.corpus_dir}: corpus directory not found")
    files = sorted(
        (p for p in pack.corpus_dir.iterdir() if is_source_file(p)), key=lambda p: p.name
    )
    documents = [document_from_file(p, pack) for p in files]
    if not documents:
        raise CorpusError(f"{pack.corpus_dir}: no source documents")

    seen: set[str] = set()
    for doc in documents:
        if doc.id in seen:
            raise CorpusError(f'duplicate id "{doc.id}"; ids must be unique')
        seen.add(doc.id)
    return documents
