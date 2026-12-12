# Retrieval eval — `bm25-ts`

- Date: 2026-12-11
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-06 (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0


> **Label change only, same corpus and retriever as `2026-12-06-retrieval-bm25-ts-corpus-30.md`.**
> The owner reviewed q097–q110 (now `reviewed: true`) and decided that § 147 AO also answers the
> six retention cases q009, q011, q012, q014, q051, q064: `expected_docs` is now
> `["HGB-257", "AO-147"]`. `expected_spans` are unchanged (still HGB-257 sections).
>
> Effect: none on Hit@1, Hit@3, Recall@5 or MRR (HGB-257 already ranks first on five of the six;
> on q012 it is second, behind AO-108). nDCG@10 0.842 → 0.843: AO-147 now counts as a relevant
> document where it was ranked. The random-ranking floor rises slightly (0.037 → 0.039) because six
> cases have two relevant documents. All 98 graded cases are now reviewed.

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.714 | 0.918 | 0.908 | 0.818 | 0.843 |
| random ranking (expected) | 98 | 0.039 | 0.115 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-ts` |
|---|---|
| Hit@1 | 0.714 |
| MRR | 0.818 |
| Recall@5 | 0.908 |
| span Hit@1 | 0.337 |
| span MRR | 0.483 |
| span Recall@5 | 0.616 |
| chars in top 5 | 3,165 |
| chars in top 12 | 8,540 |
| client cases exposed@5 | 0.150 |
| client cases exposed@12 | 0.250 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 78 | 0.667 | 0.910 | 0.904 | 0.788 | 0.819 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.500 | 0.750 | 0.625 | 0.661 | 0.682 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 82 | 0.695 | 0.927 | 0.909 | 0.808 | 0.836 |
| formal | 16 | 0.812 | 0.875 | 0.906 | 0.865 | 0.878 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 88 | 0.716 | 0.943 | 0.926 | 0.827 | 0.854 |
| staff | 10 | 0.700 | 0.700 | 0.750 | 0.734 | 0.742 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q010 | answerable | Darf ich Papierrechnungen einscannen und das Original wegwerfen? | HGB-257, GoBD | UStG-14, GoBD, StBerG-2 |
| q012 | answerable | Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie? | HGB-257, AO-147 | AO-108, HGB-257, AO-149 |
| q018 | answerable | Mein Steuerberater erstellt meine Erklärung, aber das Finanzamt hat sie vorzeitig angefordert. Wie viel Zeit habe ich? | AO-149 | KANZLEI-FRIST-01, AO-149, AO-109 |
| q019 | answerable | Warum wurde ausgerechnet ich per Zufall für eine frühere Abgabe ausgewählt? | AO-149 | GoBD, AO-149, E-Rechnung-2026 |
| q020 | answerable | Das Finanzamt hat meine Steuern geschätzt. Muss ich trotzdem noch eine Erklärung abgeben? | AO-149 | AO-152, UStG-18, AO-149 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, UStG-12, UStG-19 |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | UStG-14a, UStG-13b, KANZLEI-FRIST-01 |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, UStG-13b, UStG-18 |
| q028 | multi_hop | Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen? | UStG-13b, UStG-19 | UStG-18, UStG-19, UStG-13b |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | GoBD, KANZLEI-ANNAHME-01, E-Rechnung-2024 |
| q040 | answerable | Ab wann bin ich offiziell Ihr Mandant? | KANZLEI-ONBOARD-01 | KANZLEI-FRIST-01, KANZLEI-ONBOARD-01, AO-108 |
| q044 | answerable | Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben. | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01 | E-Rechnung-2024, UStG-18, AO-152 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | EStG-7g, E-Rechnung-2024 |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-152, AO-108, AO-109 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, AO-149, GoBD |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, AO-108, AO-109 |
| q075 | answerable | Ich will nächstes Jahr eine neue Maschine für meinen Betrieb kaufen. Kann ich die Kosten schon dieses Jahr steuerlich berücksichtigen? | EStG-7g | EStG-7, EStG-7g, GoBD |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | E-Rechnung-2024, E-Rechnung-2026, KANZLEI-ANNAHME-01 |
| q080 | answerable | Reicht es, wenn ich Rechnungen, die per E-Mail als PDF kommen, ausdrucke und abhefte? | GoBD | E-Rechnung-2024, GoBD, UStG-14 |
| q081 | answerable | Muss ich die E-Mail aufheben, mit der mir eine Rechnung als Anhang geschickt wurde? | GoBD | E-Rechnung-2024, GoBD, E-Rechnung-2026 |
| q083 | answerable | Darf der Betriebsprüfer selbst Daten aus unserer Buchhaltungssoftware herunterladen? | GoBD | AO-147, KANZLEI-ANNAHME-01, GoBD |
| q086 | answerable | Muss ich die Zahlungsbestätigungen von meinem Zahlungsdienstleister aufbewahren? | GoBD | AO-147, HGB-257, GoBD |
| q088 | answerable | Ich darf meine Rechnungen noch auf Papier schreiben. Muss ich trotzdem E-Rechnungen empfangen können? | E-Rechnung-2024 | UStG-14, E-Rechnung-2024, GoBD |
| q089 | answerable | Ist eine PDF-Rechnung, die ich per E-Mail verschicke, eine E-Rechnung? | E-Rechnung-2024 | GoBD, E-Rechnung-2024, UStG-14 |
| q090 | answerable | Welche umsatzsteuerliche Folge hat ein Formatfehler in einer E-Rechnung? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, UStG-14a |
| q091 | answerable | Mein Kunde hat Skonto abgezogen. Muss ich die E-Rechnung berichtigen? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, UStG-15 |
| q092 | answerable | Bis wann darf ich in einer Endrechnung als E-Rechnung die Anzahlungen nur als Summe abziehen? | E-Rechnung-2026 | UStG-15, E-Rechnung-2026, EStG-7g |
| q094 | answerable | Ist es eine Ordnungswidrigkeit, wenn ich eine PDF-Rechnung schicke, obwohl ich eine E-Rechnung ausstellen müsste? | E-Rechnung-2026 | UStG-14, E-Rechnung-2026, E-Rechnung-2024 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **14.54** (q049: _Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **44 of 98** answerable questions (45%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
