# Corpus — how to add and change sources

This folder **is** the knowledge base. Everything the assistant can answer from lives here as a
plain file. `apps/web/data/corpus.json` is generated output — never edit it by hand.

## Adding a source

**A statute from gesetze-im-internet.de:** add a line to
`services/rag/domains/steuer/import-sources.sh`, run `make import-sources`, then write its `aliase`
by hand in the new file. The importer writes the file below for you, checks it, and keeps your
aliases when it is run again ([ADR 0008](../docs/adr/0008-import-sources-to-markdown.md)).

**A PDF or an HTML file** (a BMF-Schreiben, a page saved by hand): not here, in the drop-box.
Put the file in [`sources/`](../sources/README.md), write a `<id>.toml` next to it that says what
the document is and where its text starts and ends, and run `make ingest`. The file written here
is generated: change the description and re-import, never this file
([ADR 0009](../docs/adr/0009-drop-box-and-consolidated-guidance.md)).

**Text you write yourself** (a firm handbook page):

1. Drop a file in this folder: `.md` or `.txt`
2. Give it a front-matter header (see below)
3. Run `make ingest` from the repository root

That's it. The web build runs ingest automatically, so a `git push` to Vercel picks up new sources
without any code change.

## Front-matter format

Every `.md` / `.txt` file starts with this block. A `sources/<id>.toml` description holds the same
fields under `[document]`, in English (`work`, `citation`, `title`, `source_url`, `version`,
`aliases`).

```
---
id: UStG-19
tier: gesetz
werk: Umsatzsteuergesetz (UStG)
fundstelle: § 19 UStG
titel: Besteuerung der Kleinunternehmer
quelle: https://dejure.org/gesetze/UStG/19.html
stand: Fassung aufgrund des Jahressteuergesetzes 2024, in Kraft seit 01.01.2025
aliase: Kleinunternehmerregelung | Umsatzgrenze | muss ich Umsatzsteuer zahlen
---

(1) ¹Ein von einem im Inland … ← verbatim source text from here down
```

| Field | Required | Purpose |
|---|---|---|
| `id` | yes | Citation ID shown in answers. Must be unique. Keep it short and readable. |
| `tier` | yes | `gesetz`, `verwaltungsanweisung`, or `kanzlei`. Drives the coloured badge and stops statute being confused with firm policy. |
| `werk` | yes | Full name of the source work |
| `fundstelle` | yes | The citation itself, e.g. `§ 19 UStG` |
| `titel` | yes | Human title of the provision |
| `quelle` | yes | Public URL, or `intern` for firm documents (no link). Each section links deeper where the source allows: an anchor (dejure.org), a text fragment (gesetze-im-internet.de), a PDF page (ADR 0011) |
| `stand` | no | Version/date. Strongly recommended — this is what lets a citation say *which version* of the law it is. |
| `seiten` | no | Written by the PDF import, never by hand: the page of the source PDF where a margin number starts, `1=3 \| 5=4` (Rz. 1–4 on page 3). A citation opens the PDF there |
| `aliase` | no | **The highest-leverage field.** Pipe-separated colloquial terms a client would actually use. |

### Why `aliase` matters more than it looks

§ 19 UStG never contains the word "Kleinunternehmerregelung" — the statute is headed "Besteuerung der
Kleinunternehmer". Without an alias, the single most common client question in Germany would not
retrieve the paragraph that answers it. Aliases are weighted 3× in the index. When you add a source,
spend the time here: write down how a *client* would phrase it, not how a lawyer would.

Aliases belong to the document and are indexed with **each of its sections**. For a statute with
a handful of Absätze that is what you want. For a long guidance it is not: the GoBD have 185
sections, and one alias ("digitale Belege") outranked § 257 HGB for an unrelated question. The
GoBD have no aliases, measured in `eval/reports/2026-12-05-retrieval-bm25-ts-gobd.md`, and
neither have the E-Rechnung letters (73 and 28 sections).

## Validation

`make ingest` refuses to build a broken index. It fails on a missing front-matter block, a missing
required field, an invalid `tier`, a duplicate `id`, or a document under 50 characters. A warning is
printed for any source with no aliases.

## Check your work

```bash
npm --prefix apps/web run test:retrieval
```

Runs realistic German questions against the index and prints which chunk won. Add a case there when
you add a source — that's how you find out an alias is missing before a reviewer does.

## Copyright

German federal statutes, ordinances, official decrees and administrative circulars are **amtliche
Werke** and free of copyright under **§ 5 UrhG**. They can be reproduced verbatim.

Commercial content is not: **do not** ingest DATEV help articles, Haufe, Beck, NWB or textbook
material into a public repository. If a firm wants its licensed material searchable, that belongs in
a private, per-tenant corpus — which is a product decision, not a demo one.
