"""Read a corpus directory of Markdown/text files with a front-matter header.

A source file looks like this::

    ---
    id: UStG-19
    tier: gesetz
    titel: Besteuerung der Kleinunternehmer
    ...
    ---
    (1) ¹Ein von einem ... Unternehmer bewirkter Umsatz ...

The rules deliberately match ``apps/web/scripts/ingest.ts`` line for line, so that both sides
read the corpus the same way; ``tests/test_ingest_parity.py`` checks it on the real corpus. Change
one, change the other, until the TypeScript ingestion is retired.
"""

from __future__ import annotations

import re
from pathlib import Path

from rag.domain import PUBLIC, REQUIRED_FIELDS, DomainPack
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
        # A PDF is imported once into Markdown through the drop-box (ADR 0009), so both corpus
        # readers see the same text. The TypeScript ingest still reads one through an optional
        # package; no source uses that path.
        raise CorpusError(
            f"{path.name}: a PDF does not go into the corpus. Put it in the drop-box (sources/) "
            "with a <id>.toml description and run `make ingest` (ADR 0009)"
        )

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
    visibility = pack.default_visibility[tier]
    public_sections = _public_sections(header.get(key["public_sections"], ""), text, path, pack)
    if public_sections and visibility == PUBLIC:
        raise CorpusError(
            f'{path.name}: "{key["public_sections"]}" is set, but tier "{tier}" is public anyway'
        )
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
        visibility=visibility,
        public_sections=public_sections,
        pages=_pages(header.get(key["pages"], ""), path, pack),
    )


def _pages(raw: str, path: Path, pack: DomainPack) -> tuple[tuple[str, int], ...]:
    """Parse "1=3 | 5=4": section 1 starts on page 3, section 5 on page 4.

    Whether each section exists is checked by the chunker, which knows the sections.
    """
    pages: list[tuple[str, int]] = []
    for entry in (e.strip() for e in raw.split(pack.alias_separator) if e.strip()):
        section, sep, page = entry.partition("=")
        if not sep or not section.strip() or not page.strip().isdigit() or int(page) < 1:
            raise CorpusError(f'{path.name}: page entry "{entry}" is not "section=page"')
        if pages and int(page) < pages[-1][1]:
            raise CorpusError(f'{path.name}: page entry "{entry}" goes back a page')
        pages.append((section.strip(), int(page)))
    if len({s for s, _ in pages}) < len(pages):
        raise CorpusError(f"{path.name}: a section is listed twice in the pages")
    return tuple(pages)


def _public_sections(raw: str, text: str, path: Path, pack: DomainPack) -> tuple[str, ...]:
    """Parse the list of public sections and check that each one exists in the text.

    A section exists if a line of the text starts with its label ("1.4 Erstberatung"). A label
    that matches nothing is a typo, and a typo here would silently keep a section internal or,
    worse, point at the wrong one: reject it.
    """
    sections = tuple(s.strip() for s in raw.split(pack.alias_separator) if s.strip())
    for section in sections:
        if not re.search(rf"^{re.escape(section)}\s", text, re.MULTILINE):
            raise CorpusError(f'{path.name}: public section "{section}" not found in the text')
    return sections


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
