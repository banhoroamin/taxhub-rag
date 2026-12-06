"""Import an official source into the corpus as a Markdown file with front matter.

    uv run python -m rag.ingest.importer html <url or file> --id UStG-14 --tier gesetz \\
        --work "Umsatzsteuergesetz (UStG)" --citation "§ 14 UStG" --version "..." \\
        [--title ...] [--aliases "a | b"] [--source-url ...]

The tax pack's imports are listed in ``domains/steuer/import-sources.sh``. PDF sources (the
BMF-Schreiben) get their reader with the first one that enters the corpus.

Why import into Markdown instead of reading HTML and PDF at index time: the corpus file is what a
reviewer checks against the official text, what the golden set's spans point into, and what
both corpus readers (Python and ``apps/web/scripts/ingest.ts``) already read in parity. Parsing
happens once, here, and its result is a diff anyone can read (ADR 0008).

Re-importing a source that is already in the corpus replaces its text and the fields given on the
command line, and keeps every other front-matter field: the aliases written by hand survive a
refresh of the statute text.
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

from rag.domain import DomainPack, PackError, active_pack
from rag.ingest.html import decode, html_to_text, page_title
from rag.ingest.markdown import CorpusError, document_from_file, parse_front_matter
from rag.ingest.sentences import number_sections

FETCH_TIMEOUT_S = 30
"""A stalled server must not hang the import (CLAUDE.md: timeouts exist for a reason)."""
USER_AGENT = "taxhub-rag-importer"

# Front-matter keys in the order they are written; the pack maps them to its own names.
_HEADER_ORDER = (
    "id",
    "tier",
    "work",
    "citation",
    "title",
    "source_url",
    "version",
    "aliases",
    "public_sections",
    "pages",
)


def fetch(source: str) -> tuple[bytes, str | None]:
    """The bytes of a URL or local file, and the charset the server declared (if any)."""
    if source.startswith(("http://", "https://")):
        request = urllib.request.Request(source, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_S) as response:
            return response.read(), response.headers.get_content_charset()
    return Path(source).read_bytes(), None


def with_sentence_numbers(text: str, tier: str | None, pack: DomainPack) -> str:
    """Number the sentences of each section, for the tiers the pack counts sentences in."""
    rules = pack.sentences
    marker = pack.marker_for(tier) if tier else None
    if rules is None or tier not in rules.tiers or marker is None:
        return text
    return number_sections(text, marker.pattern, rules)


def render(header: dict[str, str], text: str, pack: DomainPack) -> str:
    """A corpus file: front matter in the pack's key names, a blank line, the verbatim text."""
    lines = ["---"]
    for field in _HEADER_ORDER:
        value = header.get(field)
        if value:
            lines.append(f"{pack.field_names[field]}: {value}")
    lines += ["---", text.strip(), ""]
    return "\n".join(lines)


def existing_header(path: Path, pack: DomainPack) -> dict[str, str]:
    """Core field → value of a corpus file that is already there, so a re-import keeps it."""
    if not path.exists():
        return {}
    raw, _ = parse_front_matter(path.read_text(encoding="utf-8"), path.name)
    return {f: raw[k] for f, k in pack.field_names.items() if raw.get(k)}


def import_source(
    pack: DomainPack,
    text: str,
    fields: dict[str, str],
    target_dir: Path | None = None,
    keep_fields: bool = True,
) -> Path:
    """Write ``text`` with ``fields`` to ``<corpus>/<id>.md`` and validate the result.

    With ``keep_fields``, front-matter fields of an existing file that ``fields`` does not give
    are kept (hand-written aliases). Without it, ``fields`` is the whole header: the drop-box's
    descriptions hold every field, so a field removed there must disappear from the corpus too.

    The file is read back with the corpus reader, so an import can never leave a file the
    ingestion would reject (missing field, unknown tier, text too short).
    """
    directory = target_dir or pack.corpus_dir
    path = directory / f"{fields['id']}.md"
    kept = existing_header(path, pack) if keep_fields else {}
    header = kept | {k: v for k, v in fields.items() if v}
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    path.write_text(render(header, text, pack), encoding="utf-8")
    try:
        document_from_file(path, pack)
    except CorpusError:
        if previous is None:
            path.unlink()
        else:
            path.write_text(previous, encoding="utf-8")
        raise
    return path


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m rag.ingest.importer", description=__doc__)
    parser.add_argument("format", choices=["html"])
    parser.add_argument("source", help="URL or local file")
    parser.add_argument("--id", required=True)
    parser.add_argument("--tier")
    parser.add_argument("--work")
    parser.add_argument("--citation")
    parser.add_argument("--title", help="default: the title on the page, if the pack says where")
    parser.add_argument("--source-url", help="default: the source, if it is a URL")
    parser.add_argument("--version")
    parser.add_argument("--aliases")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    try:
        pack = active_pack()
        if pack.html_layout is None:
            raise CorpusError(f"pack {pack.name} has no [import.html] layout")
        raw, charset = fetch(args.source)
        markup = decode(raw, charset)
        tier = args.tier or existing_header(pack.corpus_dir / f"{args.id}.md", pack).get("tier")
        text = with_sentence_numbers(html_to_text(markup, pack.html_layout), tier, pack)
        title = args.title or page_title(markup, pack.html_layout)
        is_url = args.source.startswith(("http://", "https://"))
        fields: dict[str, str | None] = {
            "id": args.id,
            "tier": args.tier,
            "work": args.work,
            "citation": args.citation,
            "title": title,
            "source_url": args.source_url or (args.source if is_url else None),
            "version": args.version,
            "aliases": args.aliases,
        }
        path = import_source(pack, text, {k: v for k, v in fields.items() if v is not None})
    except (PackError, CorpusError, ValueError, OSError) as error:
        print(f"✗ {error}", file=sys.stderr)
        return 1
    print(f"✓ {path} ({len(text)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
