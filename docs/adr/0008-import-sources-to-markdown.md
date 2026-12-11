# 0008. Official sources are imported into Markdown, not parsed at index time

- Status: Accepted
- Date: 2026-12-05
- Roadmap: Phase 1, tasks 1–2 (corpus expansion, parsers)

## Context

Phase 1 grows the corpus from 8 to 30–50 sources. Statutes come as HTML pages
(gesetze-im-internet.de, one page per §), tax-authority guidance as PDF (BMF-Schreiben). The
roadmap asks for HTML and PDF parsers that produce the same `Document` model as the Markdown
reader.

Two places could run those parsers:

- **At index time.** The corpus folder holds `.html` and `.pdf` files; every ingestion parses them.
  But two ingestions read the corpus today, the Python core and `apps/web/scripts/ingest.ts`, and a
  parity test holds them to the same chunks. Parsing at index time means writing every parser
  twice, in two languages, and keeping them in parity until the web ingestion is retired.
- **Once, at import time.** A Python importer fetches the page, extracts the text and writes
  `corpus/<id>.md` with its front matter. Both ingestions keep reading Markdown.

## Decision

Sources are imported. `python -m rag.ingest.importer html <url> --id … --citation …` writes a
corpus file; the Markdown file is the corpus, and the HTML page is where it came from (`quelle`).

- **The reader is generic, the page layout is pack data.** `rag/ingest/html.py` keeps one element
  of a page and turns paragraphs and lists into line breaks. Which element holds the statute
  (`jnhtml`), which one is a paragraph (`jurAbsatz`), which one to drop (sentence numbers, `Rec`)
  is written in `pack.toml` under `[import.html]`.
- **Re-importing is safe.** Fields given on the command line and the text are replaced; every other
  front-matter field is kept, so hand-written aliases survive a refresh of the statute text.
- **An import cannot leave a broken file.** The written file is read back with the corpus reader;
  if it is rejected, the previous version is restored.
- **Imports are reproducible.** `services/rag/domains/steuer/import-sources.sh` lists every
  imported source with its provenance (`make import-sources`).

## Consequences

- One parser per format, in Python only; `ingest.ts` and the parity test do not change.
- A reviewer reads the corpus as text and diffs it against the official page. A statute amendment
  shows up as a text diff in a pull request, which is how it should be reviewed.
- The text is a snapshot: a change on the official page reaches the corpus only by re-importing.
  `stand` says which version the text is and when it was fetched.
- Statutes imported from gesetze-im-internet.de have no sentence numbers (dropped as `Rec`); the
  four statutes taken earlier from dejure.org keep them glued to the first word ("1Ein").
  Superseded by [ADR 0010](0010-sentence-numbers-in-the-corpus.md): every statute now carries
  them as superscripts ("¹Ein").
  Sentence-level structure (`Satz`) is a separate Phase 1 task and will treat both.
- The PDF reader follows the same rule and came with the first BMF-Schreiben (GoBD). Raw files
  and their descriptions now live in a drop-box, `sources/` ([ADR 0009](0009-drop-box-and-consolidated-guidance.md)).
- When the Python service builds the index itself (Phase 3), parsing at index time becomes
  possible again; this decision should then be revisited, not assumed.
