"""The drop-box: import every source described in the pack's inbox (``sources/`` in the tax pack).

    uv run python -m rag.ingest.inbox          # also the first step of `make ingest`

To add a document: put the raw file (a PDF, an HTML page) in the inbox, write ``<id>.toml`` next to
it, run ``make ingest``. The description is committed; the raw file is not (it is downloaded
again from ``source_url``). The corpus file the import writes is committed and reviewed like any
other text change (ADR 0008).

A description has three parts::

    [document]                  # the corpus file's front matter, in the core's field names
    id = "GoBD"
    tier = "verwaltungsanweisung"
    ...
    aliases = ["Grundsätze ordnungsmäßiger Buchführung", "..."]

    [source]
    file = "2019-11-28-GoBD-1.pdf"
    sha256 = "..."              # the file the description was checked against
    start = '^1\\. Allgemeines'  # where the body starts and ends (PDF: drops cover, contents)
    end = '^Dieses Schreiben wird'

    note = "[Geändert durch {changes}]"
    [[letter]] ...              # optional: amending letters, applied in order (rag.ingest.amend)
    [[amendment]] ...
    [[skipped]] ...

A description whose raw file is missing is skipped, not an error: a fresh clone, CI and the
deployed app build from the committed corpus files and never need the raw files. A file whose
checksum differs is an error: the amendments were checked against one version of the text.
"""

from __future__ import annotations

import hashlib
import sys
import tomllib
from pathlib import Path
from typing import Any

from rag.domain import DomainPack, PackError, active_pack
from rag.ingest.amend import AmendmentError, apply, parse
from rag.ingest.html import decode, html_to_text
from rag.ingest.importer import import_source
from rag.ingest.markdown import CorpusError
from rag.ingest.pdf import pdf_to_text

_DOCUMENT_KEYS = ("id", "tier", "work", "citation", "title", "source_url", "version", "aliases")
_SOURCE_KEYS = ("file", "sha256", "start", "end")


class InboxError(ValueError):
    pass


def _text(pack: DomainPack, raw_file: Path, source: dict[str, Any]) -> str:
    if raw_file.suffix.lower() == ".pdf":
        if pack.pdf_layout is None:
            raise InboxError(f"pack {pack.name} has no [import.pdf] layout")
        return pdf_to_text(raw_file, pack.pdf_layout, source.get("start"), source.get("end"))
    if raw_file.suffix.lower() in (".html", ".htm"):
        if pack.html_layout is None:
            raise InboxError(f"pack {pack.name} has no [import.html] layout")
        return html_to_text(decode(raw_file.read_bytes()), pack.html_layout)
    raise InboxError(f"{raw_file.name}: no reader for {raw_file.suffix!r} files")


def import_description(pack: DomainPack, path: Path, target_dir: Path | None = None) -> Path | None:
    """Import the document ``path`` describes; None if its raw file is not in the inbox."""
    with path.open("rb") as f:
        raw = tomllib.load(f)
    document = raw.get("document", {})
    source = raw.get("source", {})
    for table, keys, name in (
        (document, _DOCUMENT_KEYS, "document"),
        (source, _SOURCE_KEYS, "source"),
    ):
        if set(table) - set(keys):
            raise InboxError(
                f"{path.name}: unknown keys in [{name}]: {sorted(set(table) - set(keys))}"
            )
    if "file" not in source or "id" not in document:
        raise InboxError(f"{path.name}: [source] file and [document] id are required")

    raw_file = path.parent / source["file"]
    if not raw_file.is_file():
        return None
    if "sha256" in source:
        digest = hashlib.sha256(raw_file.read_bytes()).hexdigest()
        if digest != source["sha256"]:
            raise InboxError(
                f"{raw_file.name}: checksum {digest} differs from the description's. The "
                "amendments were checked against another file: check them again, then update "
                "sha256."
            )

    text = _text(pack, raw_file, source)
    amendments = parse(raw)
    if amendments.letters:
        headings = pack.pdf_layout.heading_patterns if pack.pdf_layout else ()
        text = apply(text, amendments, headings)

    fields = {k: v for k, v in document.items() if k != "aliases"}
    if "aliases" in document:
        separator = f" {pack.alias_separator} "
        fields["aliases"] = separator.join(document["aliases"])
    return import_source(pack, text, fields, target_dir, keep_fields=False)


def main() -> int:
    try:
        pack = active_pack()
    except PackError as error:
        print(f"✗ {error}", file=sys.stderr)
        return 1
    if pack.inbox_dir is None or not pack.inbox_dir.is_dir():
        print(f"inbox: pack {pack.name} has no inbox directory, nothing to import")
        return 0
    failed = 0
    for path in sorted(pack.inbox_dir.glob("*.toml")):
        try:
            written = import_description(pack, path)
        except (InboxError, AmendmentError, CorpusError, ValueError, OSError) as error:
            print(f"✗ {path.name}: {error}", file=sys.stderr)
            failed += 1
            continue
        if written is None:
            print(f"- {path.name}: raw file not in the inbox, corpus file kept as it is")
        else:
            print(f"✓ {path.name} → {written}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
