> **E-Rechnung: the BMF-Schreiben of 15.10.2024 (consolidated with the amending letter of
> 15.10.2025) and the supplementary letter of 15.10.2026.** The corpus grows from 18 documents
> (327 sections) to 20 (428): 73 margin numbers (Rn.) for the consolidated letter, five of them
> inserted in 2025 (`rz6a`, `rz6b`, `rz35a`, `rz51a`, `rz51b`), and 28 for the 2026 letter. Same
> index weights, no aliases. q058 moves from `out_of_corpus` to `answerable`; q087–q096 are new.
> All eleven are `reviewed: false`. "Before" is `main` (18 documents) with the golden set of
> `main`; "after" is this branch. Rankings in `eval/runs/`, not committed.
>
> | | before (18 docs) | **after (20 docs)** |
> |---|---|---|
> | 74 old graded cases: Hit@1 | **0.743** (55) | 0.716 (53) |
> | 74 old graded cases: MRR | **0.832** | 0.814 |
> | 74 old graded cases: span Hit@1 | **0.392** (29) | 0.365 (27) |
> | 10 E-Rechnung cases (q058, q087–q095): Hit@1 | – (not in corpus) | 0.400 (4) |
> | 10 E-Rechnung cases: MRR / span Hit@1 | – | 0.700 / 0.200 (2) |
> | all graded cases: Hit@1 / MRR | 0.743 / 0.832 (74) | 0.679 / 0.800 (84) |
>
> **A negative result on the old cases, written down.** Net two first places lost (three lost,
> one gained), the same pattern as the GoBD:
>
> - **q080** (*PDF-Rechnungen per E-Mail ausdrucken?*) → E-Rechnung-2024 Rn. 36 (transmission
>   channels) and **q081** (*die E-Mail mit der Rechnung aufheben?*) → Rn. 40 (an e-mail inbox is
>   enough to receive e-invoices). Lexical distractors: "E-Mail", "Rechnung", "PDF". The answer
>   is in the GoBD (Rz. 119, 121), now second.
> - **q027** (*200 Smartphones, Reverse-Charge*) → UStG-19 instead of UStG-13b: a close tie
>   between two statutes flipped by the new collection statistics (101 sections about invoices
>   change the document frequency of words such as "Rechnung").
> - **q010** (*Papierrechnungen einscannen*) gained: GoBD Rz. 136 is now first.
> - Span level: q001 (demo question 1) now ranks § 19 Abs. 3 first, an expected span (gain);
>   q051 ranks HGB-257 Abs. 2 above Abs. 4 (loss). q044 and q077 were misses before and stay
>   misses, with an E-Rechnung passage on top.
>
> The three demo questions keep their top passages (q001, q050 on § 19 UStG; q054, the refusal,
> on HGB-257 at a low score).
>
> **The E-Rechnung cases are hard for BM25.** Four of ten rank the right document first, two the
> right Rn. Misses, by cause:
>
> - **Two documents on one topic.** q090 (*Formatfehler*) ranks the 2026 letter's Rn. 22, which
>   quotes the definition ("Formatfehlers in Rn. 6a"), above Rn. 6a itself (third). q091
>   (*Skonto, berichtigen?*) ranks the 2026 letter's Rn. 20 (Rechnungsberichtigung) first;
>   Rn. 51a is not in the top 3. The two letters share their vocabulary; only the meaning tells
>   them apart.
> - **Statutes first.** q088 (*E-Rechnungen empfangen?*) ranks § 14 Abs. 1 UStG first, q092
>   (*Anzahlungen in der Endrechnung*) § 15 Abs. 5 UStG, q094 (*Ordnungswidrigkeit?*) three
>   Absätze of § 14 UStG; the expected Rn. is second or below. q089 (*PDF per E-Mail*) ranks
>   GoBD Rz. 119.
> - **Wording.** q058 (*Ab wann muss ich ... ausstellen?*) finds the right document but Rn. 10,
>   not the transition rules (Rn. 63, 64), which say "bis zum Ablauf des Kalenderjahres", not
>   "ab wann".
>
> These are the cases dense retrieval and contextual headers (Phase 2) are meant for. No tuning
> was done here: aliases cannot help (they would be indexed with all 73 or 28 sections, see the
> GoBD report).
>
> **Refusal cases.** q055 now has an E-Rechnung-2026 passage first (score 6.1, was GoBD at 5.9).
> The new near-miss q096 (*Meldesystem, ab wann?*) ranks E-Rechnung passages first at 9.3: the
> letters mention the reporting system and give no date, so the model must refuse. A threshold
> strict enough to refuse every out-of-corpus question would now refuse 55% of answerable ones
> (was 47%). The conclusion below holds.
>
> **What the import is.** The 2024 PDF is extracted; part I of the 2025 letter restates every
> margin number it changes (changes in bold), so each one is a `set` (Rn. 17, 22, 24, 35, 60,
> 61) or an `add` (6a, 6b, 35a, 51a, 51b), plus one heading. Part II of the 2025 letter amends
> the Umsatzsteuer-Anwendungserlass, which the corpus does not hold: skipped with a reason. The
> 2026 letter supplements, not amends; it is its own document (Rn. 1–28), without its part II
> (UStAE) and its Anwendungsregelung. See `sources/E-Rechnung-2024.toml` and
> `sources/E-Rechnung-2026.toml`. Citations read "BMF E-Rechnung 2024 Rz. 35" although the
> letters say "Rn.": the pack has one citation format for guidance, and Rz. and Rn. are the same
> margin numbers.
>
> **After review (2026-12-06).** The owner accepted the 11 new cases. q079 now also expects
> E-Rechnung-2024 Rn. 60 (the VAT side of the same rule): span Recall@5 0.613 → 0.609, every
> other number unchanged. The generated part below is that re-run.

# Retrieval eval — `bm25-ts`

- Date: 2026-12-06
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-06 (20 documents, 428 sections)
- Cases: 84 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 84 | 0.679 | 0.929 | 0.917 | 0.800 | 0.827 |
| random ranking (expected) | 84 | 0.055 | 0.164 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-ts` |
|---|---|
| Hit@1 | 0.679 |
| MRR | 0.800 |
| Recall@5 | 0.917 |
| span Hit@1 | 0.345 |
| span MRR | 0.480 |
| span Recall@5 | 0.609 |
| chars in top 5 | 3,200 |
| chars in top 12 | 8,778 |
| client cases exposed@5 | 0.161 |
| client cases exposed@12 | 0.253 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 68 | 0.618 | 0.926 | 0.904 | 0.765 | 0.799 |
| exact_ref | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 8 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 3 | 0.667 | 0.667 | 0.833 | 0.733 | 0.692 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 71 | 0.662 | 0.930 | 0.908 | 0.791 | 0.819 |
| formal | 13 | 0.769 | 0.923 | 0.962 | 0.849 | 0.868 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 75 | 0.680 | 0.933 | 0.913 | 0.804 | 0.830 |
| staff | 9 | 0.667 | 0.889 | 0.944 | 0.763 | 0.795 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q003 | answerable | Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle? | UStG-19 | HGB-257, UStG-19, GoBD |
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | KANZLEI-ONBOARD-01, UStG-18, UStG-19 |
| q012 | answerable | Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie? | HGB-257 | AO-149, HGB-257, AO-233a |
| q019 | answerable | Warum wurde ausgerechnet ich per Zufall für eine frühere Abgabe ausgewählt? | AO-149 | GoBD, AO-149, E-Rechnung-2026 |
| q020 | answerable | Das Finanzamt hat meine Steuern geschätzt. Muss ich trotzdem noch eine Erklärung abgeben? | AO-149 | AO-152, UStG-18, AO-149 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, EStG-6, UStG-19 |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | UStG-14a, UStG-13b, KANZLEI-FRIST-01 |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, UStG-13b, UStG-18 |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | GoBD, KANZLEI-ANNAHME-01, E-Rechnung-2024 |
| q040 | answerable | Ab wann bin ich offiziell Ihr Mandant? | KANZLEI-ONBOARD-01 | AO-149, KANZLEI-FRIST-01, KANZLEI-ONBOARD-01 |
| q044 | answerable | Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben. | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01 | E-Rechnung-2024, UStG-18, AO-152 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | EStG-7g, E-Rechnung-2024 |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-152, AO-149, KANZLEI-FRIST-01 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, AO-149, GoBD |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, AO-152, KANZLEI-FRIST-01 |
| q076 | answerable | Ab wann muss ich Zinsen zahlen, wenn ich Einkommensteuer nachzahlen muss? | AO-233a | AO-149, AO-233a, E-Rechnung-2026 |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | E-Rechnung-2024, KANZLEI-ANNAHME-01, E-Rechnung-2026 |
| q080 | answerable | Reicht es, wenn ich Rechnungen, die per E-Mail als PDF kommen, ausdrucke und abhefte? | GoBD | E-Rechnung-2024, GoBD, UStG-14 |
| q081 | answerable | Muss ich die E-Mail aufheben, mit der mir eine Rechnung als Anhang geschickt wurde? | GoBD | E-Rechnung-2024, GoBD, E-Rechnung-2026 |
| q083 | answerable | Darf der Betriebsprüfer selbst Daten aus unserer Buchhaltungssoftware herunterladen? | GoBD | KANZLEI-ANNAHME-01, GoBD, KANZLEI-HONORAR-01 |
| q086 | answerable | Muss ich die Zahlungsbestätigungen von meinem Zahlungsdienstleister aufbewahren? | GoBD | HGB-257, GoBD |
| q088 | answerable | Ich darf meine Rechnungen noch auf Papier schreiben. Muss ich trotzdem E-Rechnungen empfangen können? | E-Rechnung-2024 | UStG-14, E-Rechnung-2024, GoBD |
| q089 | answerable | Ist eine PDF-Rechnung, die ich per E-Mail verschicke, eine E-Rechnung? | E-Rechnung-2024 | GoBD, E-Rechnung-2024, UStG-14 |
| q090 | answerable | Welche umsatzsteuerliche Folge hat ein Formatfehler in einer E-Rechnung? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, UStG-14a |
| q091 | answerable | Mein Kunde hat Skonto abgezogen. Muss ich die E-Rechnung berichtigen? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, UStG-15 |
| q092 | answerable | Bis wann darf ich in einer Endrechnung als E-Rechnung die Anzahlungen nur als Summe abziehen? | E-Rechnung-2026 | UStG-15, E-Rechnung-2026, EStG-7g |
| q094 | answerable | Ist es eine Ordnungswidrigkeit, wenn ich eine PDF-Rechnung schicke, obwohl ich eine E-Rechnung ausstellen müsste? | E-Rechnung-2026 | UStG-14, E-Rechnung-2026, E-Rechnung-2024 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **15.68** (q049: _Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **46 of 84** answerable questions (55%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
