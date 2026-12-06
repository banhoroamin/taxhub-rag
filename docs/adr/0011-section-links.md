# 0011. A citation links to its section: anchor, text fragment or PDF page

- Status: Accepted
- Date: 2026-12-06
- Roadmap: Phase 1, exit criterion "every chunk in the index resolves to a clickable `fundstelle`
  + URL"
- Extends: [ADR 0008](0008-import-sources-to-markdown.md), [ADR 0009](0009-drop-box-and-consolidated-guidance.md)

## Context

Every chunk has had a section-level citation since structural chunking ("§ 14 Abs. 2 UStG",
"GoBD Rz. 121"). Its link did not: "Quelle öffnen" opened the source document at the top. That
is a page of seven Absätze for § 14 UStG, 22 for § 18 UStG, and a 44-page PDF for the GoBD. The
reader who wants to check the cited passage has to find it again.

The sources allow different things:

- **dejure.org** (four statutes copied by hand) has an anchor per Absatz: `#Abs3`.
- **gesetze-im-internet.de** (nine statutes, the official source, ADR 0008) has no anchors.
- **BMF letters** are PDFs. A PDF viewer opens `file.pdf#page=12` at page 12, but the corpus did
  not know on which page a margin number stands.
- **The firm handbook** is internal and synthetic (`quelle: intern`). There is nothing to open.

For the official statutes, two options were weighed: link to dejure.org's anchors instead, or
stay on the official page and use a text fragment (`#:~:text=`). Browsers scroll to the text and
highlight it. Chrome, Edge and Safari support text fragments, and Firefox does from version 131;
a browser without them opens the page at the top.

## Decision

A section links into the source the text came from, with the deepest mechanism that source
allows. The mechanisms are generic and live in the core (`rag/ingest/links.py`). Which site has
which mechanism is pack data (`[[links]]` in `pack.toml`).

- **Anchor** where the page has one: `https://dejure.org/gesetze/UStG/19.html#Abs3`.
- **Text fragment** on the official statute pages:
  `…/__14.html#:~:text=%282%29,der%20Unternehmer%20eine`, which runs from the label "(2)" to the
  words after the first one.
  - The fragment starts at the label because the EStG pages print sentence numbers glued to the
    first word ("1Gewinn"). The browser test showed that a fragment cannot start inside that word,
    and cannot use the label as a prefix with the number in between. The range form works on every
    page.
  - Ingestion fails if the label occurs earlier in the document, because the browser would stop
    there.
  - All characters except letters, digits and `_.~` are percent-encoded, in both readers alike.
    `-` and `,` have a meaning in a fragment, and `quote` and `encodeURIComponent` disagree on
    which characters they leave alone.
- **PDF page** for documents imported from a PDF.
  - The PDF import records the page of every margin number and writes it into the corpus file as
    `seiten: 1=4 | 6=5 | …`, which names the margin number that opens each page.
  - The link is to the original letter (`quelle`). A margin number inserted by a later letter
    ("6a") shares the page of the one before it.
  - An amended margin number opens on its original wording. The app shows the consolidated text
    and its amendment note.
- **No link** for a source that is not a web address. The handbook is internal by design. In
  production its link would point to the firm's document system.

Chunks keep `quelle` (the document) and gain `url` (the section): `url` in Python and in
`corpus.json`. The TypeScript ingest builds the same links (`lib/abschnittslink.ts`), and the
parity test compares them chunk by chunk.

## Consequences

- **Checked against the sources:**
  - All 95 text fragments, against the official HTML pages. Every label is the first on its page,
    and every fragment end lies in its Absatz.
  - Three fragments in a browser. Each landed on its Absatz, centred and highlighted, including
    an EStG Absatz with a printed sentence number.
  - All 280 original margin numbers of the three PDFs: each stands on the recorded page.
- A text fragment depends on the page's wording. If the official text changes, the re-import
  (`make import-sources`) changes the corpus text and the fragment with it. Until then, a fragment
  that no longer matches opens the page at the top.
- dejure.org anchors were confirmed on § 19 UStG. The other three dejure copies use the same
  page template.
- Retrieval is unchanged: the indexed text is byte-identical, and `corpus.json` only gains one
  `url` per chunk. No eval run is needed for this change.
- A new source on another site links to its document until the pack gets a rule for its host.
