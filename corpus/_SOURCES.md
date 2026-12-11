# Source shopping list

Where to get real material, in priority order. Everything listed here is **amtliches Werk** under
§ 5 UrhG unless marked otherwise — free to reproduce verbatim.

*(The leading underscore parks this file so `npm run ingest` skips it.)*

---

## 1. Highest demo value: E-Rechnung

Mandatory B2B e-invoicing receipt obligation in Germany since **01.01.2025**. This is the single
topic German Mandanten are phoning their Steuerberater about right now. Nothing else on this list
will feel as current to a reviewer who knows the market.

| What | Where |
|---|---|
| § 14 UStG — Ausstellung von Rechnungen | https://dejure.org/gesetze/UStG/14.html |
| § 14a UStG — zusätzliche Pflichten | https://dejure.org/gesetze/UStG/14a.html |
| ~~BMF-Schreiben zur E-Rechnung (15.10.2024)~~ | **in the corpus** (2026-12-05): `sources/E-Rechnung-2024.toml` (consolidated with the letter of 15.10.2025) and `sources/E-Rechnung-2026.toml` (supplementary rules) |

## 2. Statutes worth adding next

Download from `dejure.org/gesetze/<GESETZ>/<paragraf>.html` — that's what I used, it serves the
verbatim text plus the amending-act history for the `stand` field.

| Paragraph | Why |
|---|---|
| § 13b UStG | Reverse Charge — constant source of client confusion |
| § 19a UStG | New Meldeverfahren for the EU-wide Kleinunternehmer scheme |
| § 152 AO | Verspätungszuschlag — pairs with § 149 for the deadline-panic scenario |
| § 233a AO | Zinsen — "what does it cost me to be late" |
| § 6 Abs. 2 EStG | GWG threshold — extremely high question frequency |
| § 7g EStG | Investitionsabzugsbetrag — the classic year-end call |
| § 4 Abs. 5 EStG | Non-deductible expenses: Bewirtung, Geschenke |
| §§ 1–3, § 57 StBerG | Scope and definition of Hilfeleistung in Steuersachen (§§ 1, 2), who may advise (§ 3), Berufspflichten — grounds the refusal path in law |

**Bulk option:** gesetze-im-internet.de publishes each law as XML at
`https://www.gesetze-im-internet.de/<kürzel>/xml.zip` (e.g. `ustg_1980`, `estg`, `ao_1977`, `hgb`).
One download gives you the whole statute; split it per paragraph on ingest. Note the site blocked my
fetch tool, so this one is yours to grab.

**Verifying a statute against the official text** (2026-12-04): single paragraphs are at
`https://www.gesetze-im-internet.de/<kürzel>/__<n>.html` and download fine with `curl`. Slugs are not
always the abbreviation: StBVV is `stbgebv`, EGAO is `aoeg_1977`, UStG is `ustg_1980`, AO is `ao_1977`.
buzer.de lists every past version of a paragraph with the amending act and its effective date, which
is what the `stand` field needs. dejure.org rate-limits repeated requests (HTTP 429).

## 3. Administrative guidance (`tier: verwaltungsanweisung`)

One document so far. All from bundesfinanzministerium.de:

- ~~**GoBD** (BMF-Schreiben 28.11.2019)~~ — **in the corpus** (2026-12-05) as a consolidated
  reading version: the 2019 text and the amending letters of 11.03.2024 and 14.07.2025, applied
  by `sources/GoBD.toml` (ADR 0009). The BMF site serves only the amending letters; the 2019 PDF
  came from the Bayerisches Landesamt für Steuern (`quelle` in the corpus file). The BMF server's
  TLS certificate chain failed to verify from here (2026-12-05); the letters were downloaded by
  hand in a browser. Not in the corpus: the Anlage (export formats, replaced in 2024).
- **AEAO** — Anwendungserlass zur Abgabenordnung
- **UStAE** — Umsatzsteuer-Anwendungserlass (very large; take only the relevant Abschnitte)
- **EStH / EStR** — amtliche Handbücher

## 4. Professional-body material

- Bundessteuerberaterkammer — https://www.bstbk.de/de/infothek (Berufsstatistik, Leitfaden
  Honorarmanagement, Merkblätter)
- Your regional Steuerberaterkammer's Mandanten-FAQ
- StBVV — the fee ordinance itself

## 5. What NOT to ingest

**DATEV help articles, Haufe, Beck, NWB, Stollfuß, textbook material.** Copyrighted. Do not put them
in a public repository. If a firm wants its licensed content searchable, that is a private per-tenant
corpus — a product decision, not a demo one. Worth saying out loud in the memo: it's exactly the kind
of thing a VC checks whether you've thought about.

---

## Imported so far (2026-12-05)

§§ 14, 14a, 15, 18 UStG, §§ 152, 233a AO, §§ 4, 6, 7g EStG, from gesetze-im-internet.de, by
`make import-sources` (list: `services/rag/domains/steuer/import-sources.sh`, ADR 0008). Added
2026-12-06 (corpus to 30): §§ 12, 19a UStG, § 7 EStG, §§ 108, 109, 147, 355 AO, §§ 2, 3, 57
StBerG. Still open from the lists above: § 1 StBerG, AEAO/UStAE extracts, § 27 Abs. 38 UStG.
The GoBD and the BMF-Schreiben on the E-Rechnung came through the drop-box (ADR 0009); q058
(*ab wann E-Rechnungen?*) is answerable since.

## Fastest path

Grab **§ 14 UStG** and the **GoBD BMF-Schreiben**. Two documents, and they cover the most topical
question in the market plus the empty `verwaltungsanweisung` tier. For each:

1. Save the text as `corpus/<ID>.md` (or `.pdf` + a `.meta` sibling)
2. Fill in the front-matter — spend your time on `aliase`
3. `make ingest && npm --prefix apps/web run test:retrieval`
