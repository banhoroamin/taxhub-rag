> **Two tokenizer fixes (`apps/web/lib/german.ts`).** Same corpus (17 documents, 142 sections),
> same golden set (78 cases), same index weights. The baseline is the run of the corpus-expansion
> report. Each fix was measured on its own (rankings in `eval/runs/`, not committed):
>
> | 66 graded cases | before | 1. stopwords | 1 + 2. amounts | 1 + 2 + magnitude (rejected) |
> |---|---|---|---|---|
> | Hit@1 | 0.758 | 0.758 | **0.773** | 0.758 |
> | MRR | 0.823 | 0.823 | **0.834** | 0.827 |
> | span Hit@1 | 0.409 | 0.409 | 0.379 | 0.379 |
> | span MRR | 0.539 | 0.538 | 0.507 | 0.511 |
>
> 1. **Stopwords with umlauts.** The list was checked against folded words but written unfolded:
>    "für" became "fuer" and passed. The list is now folded too. **Measured effect: none** (two
>    cases move one rank, q025 drops out of the top 5). The corpus-expansion report blamed these
>    words for part of its losses; that was wrong. A word present in almost every chunk has an IDF
>    near zero, so BM25 already gave it almost no weight. The fix stays as hygiene; the
>    attribution is corrected here.
> 2. **Amounts.** "40.000" (client) and "25 000" (statute) now give one token, "40000" and
>    "25000"; before, both split into "40"/"25" and "000". A number right after "Absatz",
>    "Satz", "Nummer", "Nr." or "Buchstabe" is a reference, not the start of an amount:
>    "Absatz 2 200 000 Euro" (§ 7g EStG) stays Absatz 2 and 200000. Document Hit@1 +1 case:
>    q027 (smartphones for 40.000 Euro) goes from rank 4 to 1, because "000" no longer matches
>    § 7g. **Span Hit@1 −2 cases:** q050 (*Kleinunternehmergrenze bei 22.000 Euro?*) and q065
>    (*Umsatz 24.000 Euro*) lose § 19 Abs. 1 in first place, q005 (105.000 Euro) goes from 2nd
>    to 6th.
>
> **Why the fix is kept despite the span loss.** These questions compare an amount with a
> threshold (22 000 against 25 000). Before the fix, the shared token "000" linked them to the
> Absatz that holds the threshold, but only for round amounts. Checked with the old tokenizer:
> "22.000 Euro" and "24.000 Euro" rank § 19 Abs. 1 first, "22.500 Euro" and "24.350 Euro" rank
> Abs. 6 first. The old score rewarded round numbers in the golden set, not the retriever. With
> the fix, all four rank the same way. The loss is honest: matching words cannot see that 22 000
> is below 25 000. Short chunks with inherited aliases (§ 19 Abs. 6, 2 sentences) then win, the
> weakness the parent-child comparison and contextual headers address.
>
> **Rejected: an order-of-magnitude token.** `betrag:5` added for every amount of five digits, on
> the idea that an amount is compared with a threshold of the same size. It did not bring
> § 19 Abs. 1 back to first place in any of the three cases and cost q027 its first place. Not
> merged.
>
> **Tests:** `npm run test:german` (new, in CI) holds these rules, including the § 7g trap and
> dates ("29.6.2026"), so the Python port (Phase 2) has cases to match.

# Retrieval eval — `bm25-ts`

- Date: 2026-12-05
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-05 (17 documents, 142 sections)
- Cases: 66 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 10

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 66 | 0.773 | 0.879 | 0.917 | 0.834 | 0.857 |
| random ranking (expected) | 66 | 0.064 | 0.191 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-ts` (baseline) | `bm25-ts` |
|---|---|---|
| Hit@1 | 0.758 | 0.773 |
| MRR | 0.823 | 0.834 |
| Recall@5 | 0.932 | 0.917 |
| span Hit@1 | 0.409 | 0.379 |
| span MRR | 0.539 | 0.507 |
| span Recall@5 | 0.632 | 0.594 |
| chars in top 5 | 3,560 | 3,458 |
| chars in top 12 | 10,879 | 10,813 |
| client cases exposed@5 | 0.229 | 0.229 |
| client cases exposed@12 | 0.357 | 0.371 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 52 | 0.750 | 0.865 | 0.913 | 0.814 | 0.842 |
| exact_ref | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 3 | 0.333 | 0.667 | 0.667 | 0.583 | 0.596 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 55 | 0.764 | 0.891 | 0.918 | 0.829 | 0.856 |
| formal | 11 | 0.818 | 0.818 | 0.909 | 0.859 | 0.862 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 58 | 0.793 | 0.897 | 0.922 | 0.850 | 0.872 |
| staff | 8 | 0.625 | 0.750 | 0.875 | 0.723 | 0.748 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q003 | answerable | Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle? | UStG-19 | HGB-257, UStG-19, EStG-6 |
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | KANZLEI-ONBOARD-01, UStG-18, UStG-19 |
| q010 | answerable | Darf ich Papierrechnungen einscannen und das Original wegwerfen? | HGB-257 | UStG-14, KANZLEI-ANNAHME-01, KANZLEI-HONORAR-01 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, EStG-6, UStG-19 |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | UStG-14a, UStG-13b, KANZLEI-FRIST-01 |
| q028 | multi_hop | Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen? | UStG-13b, UStG-19 | UStG-18, UStG-19, UStG-13b |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | KANZLEI-ANNAHME-01, KANZLEI-HONORAR-01, UStG-18 |
| q040 | answerable | Ab wann bin ich offiziell Ihr Mandant? | KANZLEI-ONBOARD-01 | AO-149, KANZLEI-FRIST-01, KANZLEI-ONBOARD-01 |
| q044 | answerable | Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben. | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01 | UStG-18, AO-152, AO-233a |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | EStG-7g |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-152, AO-149, KANZLEI-FRIST-01 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, EStG-7g, AO-149 |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, UStG-15, AO-152 |
| q076 | answerable | Ab wann muss ich Zinsen zahlen, wenn ich Einkommensteuer nachzahlen muss? | AO-233a | AO-149, AO-233a, UStG-18 |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | KANZLEI-ANNAHME-01, UStG-14, UStG-13b |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **12.98** (q049: _Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **33 of 66** answerable questions (50%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
