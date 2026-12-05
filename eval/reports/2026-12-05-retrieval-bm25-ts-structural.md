> **Structural chunking (Phase 1, first of three chunkers).** Same retriever, same golden set
> (72 cases, all reviewed), same queries; only the indexed unit changes: 8 whole documents
> before, 47 sections after (one per Absatz of a statute, one per numbered section of the firm
> handbook). The baseline column is the document-level run exported from `main` (d01f750) just
> before the change, scored by this version of the harness.
>
> - **Context:** the top 12 passages the app sends to the model shrink from ~20,700 to ~8,700
>   characters (−58 %); the top 5 from ~17,900 to ~3,000.
> - **Precision:** the right paragraph is ranked first in 46 % of graded cases (span Hit@1
>   0.464). In 18 of the 44 cases where the right document comes first, its first chunk is the
>   wrong paragraph. The number did not exist before; it is the floor to beat.
> - **Exposure:** client cases with an internal passage in the top 5 fall from 89 % to 30 %: a
>   public handbook section no longer drags its internal neighbours along. Nothing filters yet;
>   the Phase 4 filter has to bring this to zero.
> - **Document level, a small negative result:** Hit@1 0.804 → 0.786 (one case), MRR 0.876 →
>   0.860. Five cases changed rank, four for the worse (q006, q040, q046, q066), one for the
>   better (q044). In three of the four, short Absätze of § 149 AO (Abs. 5 has 178 characters)
>   overtake a handbook section. Every chunk inherits its document's aliases (×3) and title (×2);
>   on a short chunk these inherited words outweigh the text, and BM25's length normalisation
>   rewards that. Not tuned here: contextual headers and parent-child chunking are the planned
>   comparison, and they address exactly this.

# Retrieval eval — `bm25-ts`

- Date: 2026-12-05
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-05 (8 documents, 47 sections)
- Cases: 56 graded (with relevant documents), 16 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 56 | 0.786 | 0.964 | 0.955 | 0.860 | 0.881 |
| random ranking (expected) | 56 | 0.138 | 0.404 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-ts` (baseline) | `bm25-ts` |
|---|---|---|
| Hit@1 | 0.804 | 0.786 |
| MRR | 0.876 | 0.860 |
| Recall@5 | 0.955 | 0.955 |
| span Hit@1 | — | 0.464 |
| span MRR | — | 0.589 |
| span Recall@5 | — | 0.691 |
| chars in top 5 | 17,937 | 2,953 |
| chars in top 12 | 20,671 | 8,660 |
| client cases exposed@5 | 0.891 | 0.297 |
| client cases exposed@12 | 0.891 | 0.594 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 43 | 0.744 | 0.953 | 0.942 | 0.833 | 0.856 |
| exact_ref | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 5 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 3 | 0.667 | 1.000 | 1.000 | 0.778 | 0.848 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 45 | 0.778 | 0.956 | 0.944 | 0.852 | 0.871 |
| formal | 11 | 0.818 | 1.000 | 1.000 | 0.894 | 0.925 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 48 | 0.812 | 0.958 | 0.948 | 0.872 | 0.886 |
| staff | 8 | 0.625 | 1.000 | 1.000 | 0.792 | 0.851 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q003 | answerable | Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle? | UStG-19 | HGB-257, UStG-19, KANZLEI-ONBOARD-01 |
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | KANZLEI-ONBOARD-01, KANZLEI-FRIST-01, UStG-19 |
| q010 | answerable | Darf ich Papierrechnungen einscannen und das Original wegwerfen? | HGB-257 | KANZLEI-ANNAHME-01, KANZLEI-HONORAR-01, UStG-13b |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-19, UStG-13b, KANZLEI-ANNAHME-01 |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, UStG-13b, AO-149 |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | KANZLEI-ANNAHME-01, KANZLEI-HONORAR-01, KANZLEI-ONBOARD-01 |
| q040 | answerable | Ab wann bin ich offiziell Ihr Mandant? | KANZLEI-ONBOARD-01 | AO-149, KANZLEI-FRIST-01, KANZLEI-ONBOARD-01 |
| q044 | answerable | Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben. | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01 | HGB-257, KANZLEI-FRIST-01, KANZLEI-ANNAHME-01 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | — |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-149, KANZLEI-FRIST-01, KANZLEI-ONBOARD-01 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, AO-149, KANZLEI-ONBOARD-01 |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, KANZLEI-FRIST-01, UStG-19 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **10.16** (q056: _Wie hoch ist der Verspätungszuschlag, wenn ich die Steuererklärung zu spät abgebe?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **30 of 56** answerable questions (54%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
