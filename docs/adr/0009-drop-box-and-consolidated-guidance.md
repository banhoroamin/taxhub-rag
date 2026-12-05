# 0009. A drop-box for raw sources, and amended guidance imported as a consolidated version

- Status: Accepted
- Date: 2026-12-05
- Roadmap: Phase 1, tasks 1–3 (corpus expansion, parsers, structure-aware chunking)
- Extends: [ADR 0008](0008-import-sources-to-markdown.md)

## Context

The first BMF-Schreiben, the GoBD, raised two questions that ADR 0008 did not answer.

**Where does a raw file go?** The project began with a promise: drop a file in the project, run
the ingestion, ask questions. ADR 0008 moved parsing to import time, which kept the two corpus
readers in parity. It also turned a new HTML source into a command line in a shell script. A PDF
needs more than a URL: where its body starts and ends, which file was checked. That belongs
next to the file, not in a script.

**Which text is the GoBD?** The BMF published the GoBD on 28.11.2019 and amended them on
11.03.2024 and 14.07.2025. The amending letters do not restate the text. They list instructions
("in Rz. 11 Satz 3 the word ‚Finanzverwaltung' is replaced by ‚Finanzbehörde'", "Rz. 124 is
repealed", "Rz. 185 is added"). The BMF publishes no consolidated version. Three options:

- **The 2019 text alone.** Simple, and wrong where it was amended. The e-invoice rules of 2025
  (Rz. 119, 131) are missing, and Rz. 15 still names a 17 500 Euro threshold. The assistant would
  cite superseded wording as current, which is the failure the project exists to prevent.
- **The 2019 text and the two letters as three documents.** Faithful to what was published, but
  the letters cannot be read alone ("in Satz 3 wird jeweils das Wort … ersetzt"). The model
  would have to apply them mentally, across chunks, at answer time.
- **A consolidated reading version.** Apply every instruction to the 2019 text and record which
  letter changed which paragraph. This is what a tax practitioner reads (publishers sell exactly
  this). It is not an official text, and the corpus has to say so.

## Decision

**A drop-box.** `sources/` (the pack's `import.inbox`) holds one description per document,
`<id>.toml`, next to the raw file it names. `make ingest` first runs
`python -m rag.ingest.inbox`, which imports every description whose raw file is present, then the
usual ingestion. The description is committed. The raw file is not: it is downloaded again from
`source_url`, and its `sha256` in the description pins the version that was checked. A
description whose raw file is absent is skipped, so CI and the deployed app build from the
committed corpus files. A description holds the whole front matter: a field removed there
disappears from the corpus file (statutes imported by `import-sources.sh` keep their
hand-written fields instead, ADR 0008).

**The PDF reader** (`rag/ingest/pdf.py`, pypdf: pure Python, BSD licence; PyMuPDF is AGPL)
rebuilds one line per paragraph. It finds margin numbers by counting (a line starting "12" is
Rz. 12 only if Rz. 11 came before), rejoins words broken at line ends, and composes umlauts the
PDF stored as two characters. Page headers, heading and bullet shapes are pack data
(`[import.pdf]`).

**Consolidation as data.** Amending instructions are transcribed into the description, one
`[[amendment]]` per instruction, with its letter and item number and the letter's wording quoted
in a comment. The engine (`rag/ingest/amend.py`, domain-agnostic) applies them in order and
checks each one:

- an old wording must occur exactly as often as expected in the target paragraph, so a
  transcription error fails the import instead of silently changing nothing;
- every item of every letter is either applied or skipped with a reason (table of contents,
  annex). A forgotten item is an error.

Each changed paragraph ends with a note line, "[Geändert durch BMF-Schreiben vom 11.03.2024
(Nr. 3 a, 3 b)]". The model and a reviewer can both see the wording is consolidated, and from
what. The front matter's `stand` reads "Nichtamtliche Lesefassung, Stand 14.07.2025" and names
what is left out (contents, Anlage).

**Sections by margin number.** Guidance (`verwaltungsanweisung`) is chunked one Rz. per chunk,
`GoBD#rz76`, cited "GoBD Rz. 76". The headings right above a paragraph belong to its chunk,
because they say what the paragraph is about. The marker uses named groups in both ingestions.

## Consequences

- Adding a PDF or HTML source is: put the file in `sources/`, write `<id>.toml`, run
  `make ingest`, review the corpus diff. That is close to the original promise, with a
  description where a reviewer can see what was done to the file.
- Raw files no longer belong in `corpus/`. The Python reader rejects a PDF there. The TypeScript
  ingest still reads one through an optional package, a path no source uses. It should be
  removed so the two readers cannot disagree.
- The consolidated text is only as good as its transcription. The checks catch a wrong old
  wording, not a wrong new one: each `new` is copied from the letter and reviewed in the pull
  request, with the letter's wording quoted next to it.
- A later amending letter is one more `[[letter]]` and its instructions, and the description is
  re-imported. The 2019 text is never edited by hand.
- Measured effect (eval/reports/2026-12-05-retrieval-bm25-ts-gobd.md): one 185-section document
  shifts BM25's collection statistics for every other question. Document-level aliases are
  indexed 185 times, so the GoBD have none.
