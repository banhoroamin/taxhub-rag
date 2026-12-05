> **Corpus expansion (Phase 1, first batch).** Same retriever, same structural chunking; the
> corpus grows from 8 to 17 documents (47 → 142 sections): §§ 14, 14a, 15, 18 UStG, §§ 152, 233a
> AO, §§ 4, 6, 7g EStG, imported from gesetze-im-internet.de (ADR 0008). The golden set grows from
> 72 to 78 cases: q056, q057, q059 and q061 were out of corpus and are now answerable, six cases
> are new (q073–q078). All ten are `reviewed: false` until the owner reviews them. The baseline
> column is the index of `main` (8 documents) ranked for the same 78 questions.
>
> **Read the baseline column with care.** It scores the ten new or converted cases against a
> corpus that did not contain their documents, so most of its gap is not a retrieval gain. The
> fair comparison is the 56 cases graded in both runs, unchanged:
>
> | 56 unchanged cases | 8 documents (`main`) | 17 documents |
> |---|---|---|
> | Hit@1 | 0.786 | 0.750 |
> | MRR | 0.860 | 0.815 |
> | span Hit@1 | 0.464 | 0.429 |
>
> - **More documents, more distractors.** Nine of the 56 cases rank their document lower; none
>   ranks it higher. Two lose first place (q026, q028), q044 drops out of the top 25. This is the
>   point of the batch: on 8 documents retrieval was nearly free (random Hit@3 0.40, now 0.19).
> - **Why, measured on the tokens** (`lib/german.ts`, unchanged here):
>   1. Stopwords with umlauts are checked *after* umlaut folding: "für" becomes "fuer", which the
>      list does not contain (it has "für" and "fur"). The same holds for "über", "können",
>      "während", "würde". They count as content words, and every long Absatz contains them.
>   2. Amounts split on the thousands dot: "40.000" gives "40" and "000", and "000" matches every
>      amount over a thousand. q027 (smartphones for 40.000 Euro) now ranks § 7g EStG first,
>      through "200 000 Euro" and "für".
>   3. Aliases overlap across documents: "Rechnung bei Reverse Charge" on § 14a UStG pulls q026
>      ("Gilt Reverse Charge auch für Gebäudereinigung?") away from § 13b. The alias is correct
>      (§ 14a Abs. 5 is about reverse-charge invoices); the aliases were written before this run
>      and not tuned to it.
>   Fixes 1 and 2 are tokenizer changes and get their own before/after run; they are not mixed
>   into this one.
>   *Measured afterwards ([tokenizer report](2026-12-05-retrieval-bm25-ts-tokenizer.md)): fix 1
>   changes nothing, as stopwords already had an IDF near zero, so point 1 explains none of the
>   losses here. Fix 2 brings q027 back to first place.*
> - **The ten new and converted cases:** the right document is first in 8 of 10, the right
>   Absatz first in 4 of 10. q077 (an invoice to a French client) ranks the firm handbook first;
>   q061 needs § 4 Abs. 5 EStG, a 7,800-character Absatz with 17 numbered items (1 to 13, plus 6a–6c and 8a) that ranks
>   13th: one more case for contextual headers and parent-child chunking.
> - **Refusal:** q058 (*ab wann E-Rechnungen?*) stays out of corpus on purpose: § 14 UStG sets the
>   obligation but holds no date. It now ranks § 14 first with a score of 9.9, the strongest
>   near-miss in the set. A score threshold would now refuse 50 % of answerable questions.

# Retrieval eval — `bm25-ts`

- Date: 2026-12-05
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-05 (17 documents, 142 sections)
- Cases: 66 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 10

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 66 | 0.758 | 0.864 | 0.932 | 0.823 | 0.849 |
| random ranking (expected) | 66 | 0.064 | 0.191 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-ts` (baseline) | `bm25-ts` |
|---|---|---|
| Hit@1 | 0.667 | 0.758 |
| MRR | 0.730 | 0.823 |
| Recall@5 | 0.811 | 0.932 |
| span Hit@1 | 0.394 | 0.409 |
| span MRR | 0.500 | 0.539 |
| span Recall@5 | 0.586 | 0.632 |
| chars in top 5 | 3,070 | 3,560 |
| chars in top 12 | 8,610 | 10,879 |
| client cases exposed@5 | 0.343 | 0.229 |
| client cases exposed@12 | 0.614 | 0.357 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 52 | 0.731 | 0.846 | 0.933 | 0.800 | 0.832 |
| exact_ref | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 3 | 0.333 | 0.667 | 0.667 | 0.583 | 0.596 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 55 | 0.745 | 0.873 | 0.936 | 0.816 | 0.846 |
| formal | 11 | 0.818 | 0.818 | 0.909 | 0.859 | 0.862 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 58 | 0.776 | 0.879 | 0.940 | 0.837 | 0.863 |
| staff | 8 | 0.625 | 0.750 | 0.875 | 0.723 | 0.748 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q003 | answerable | Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle? | UStG-19 | HGB-257, UStG-19, EStG-6 |
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | KANZLEI-ONBOARD-01, UStG-18, UStG-19 |
| q010 | answerable | Darf ich Papierrechnungen einscannen und das Original wegwerfen? | HGB-257 | UStG-14, KANZLEI-ANNAHME-01, KANZLEI-HONORAR-01 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, EStG-6, UStG-19 |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | UStG-14a, UStG-13b, KANZLEI-FRIST-01 |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | EStG-7g, UStG-19, UStG-18 |
| q028 | multi_hop | Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen? | UStG-13b, UStG-19 | UStG-18, UStG-19, UStG-13b |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | KANZLEI-ANNAHME-01, KANZLEI-HONORAR-01, UStG-18 |
| q040 | answerable | Ab wann bin ich offiziell Ihr Mandant? | KANZLEI-ONBOARD-01 | AO-149, KANZLEI-FRIST-01, KANZLEI-ONBOARD-01 |
| q044 | answerable | Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben. | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01 | UStG-18, EStG-7g, HGB-257 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | EStG-7g |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-152, AO-149, KANZLEI-FRIST-01 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, EStG-7g, AO-149 |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, UStG-15, AO-152 |
| q076 | answerable | Ab wann muss ich Zinsen zahlen, wenn ich Einkommensteuer nachzahlen muss? | AO-233a | AO-149, AO-233a, UStG-18 |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | KANZLEI-ANNAHME-01, UStG-13b, UStG-14 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **13.01** (q049: _Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **33 of 66** answerable questions (50%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
