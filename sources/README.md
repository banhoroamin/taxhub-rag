# sources/ — the drop-box

Raw source files (PDF, HTML) wait here to be imported into `corpus/`
([ADR 0009](../docs/adr/0009-drop-box-and-consolidated-guidance.md)).

```
sources/
  GoBD.toml               the description: committed
  2019-11-28-GoBD-1.pdf   the raw file it names: not committed (.gitignore), downloaded again
```

## Adding a document

1. Download the file into this folder.
2. Write `<id>.toml` next to it (copy `GoBD.toml`):
   - `[document]`: the corpus front matter: `id`, `tier`, `work`, `citation`, `title`,
     `source_url`, `version`, `aliases`. The description is the whole header: a field you remove
     here disappears from the corpus file on the next import.
   - `[source]`: `file`, and for a PDF `start` / `end`, two regular expressions where the body
     starts and stops (cover page and table of contents go). `sha256` pins the file you checked.
     The PDF import also writes `seiten`: the page of each margin number in this PDF, so a
     citation opens it there (ADR 0011). `source_url` must be the same PDF.
3. Run `make ingest` from the repository root. It imports every description whose raw file is
   here, then rebuilds the index. A description without its raw file is skipped: the committed
   corpus file stays as it is.
4. Read the diff of `corpus/<id>.md` against the source, run `make eval-retrieval`, commit the
   description and the corpus file.

## Amended guidance

When a later letter amends a document instead of restating it, its instructions go into the
description as data. Each `[[amendment]]` targets a margin number (`rz = 76`, or `rz = "6a"`
for one a letter inserts between 6 and 7) or a heading (`heading = "1.6"`). The action is one of these:

| `action` | Fields | Effect |
|---|---|---|
| `replace` | `old`, `new`, `count` (default 1) | `old` must occur exactly `count` times in the target |
| `set` | `text` | new wording of the whole paragraph ("wird wie folgt gefasst") |
| `append` / `prepend` | `text`, `new_paragraph` | a sentence (or paragraph) added at the end / start |
| `add` | `text` | a new paragraph after the previous number ("wird angefügt") |

A letter that restates the paragraphs it changes instead of giving instructions (E-Rechnung
2025: "wird in folgenden Randnummern geändert bzw. ergänzt") becomes one `set` or `add` per
restated paragraph, with the paragraph as its item. A letter that supplements without amending
(E-Rechnung 2026) is a document of its own, with its own description.

Each `[[letter]]` lists all its item numbers. Every item must be applied or listed under
`[[skipped]]` with a reason, or the import fails. Copy `old` from the extracted text, not from the
letter's quotation; quote the letter's instruction in a comment above each entry.
