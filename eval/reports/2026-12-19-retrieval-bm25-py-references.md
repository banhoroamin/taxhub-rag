# Retrieval eval — `bm25-py-references`

- Date: 2026-12-19
- System: Python BM25, each case searched as its audience; references with any chain of Absatz, Satz, Nummer
- Corpus version: d7ea9e2aefad (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

> **Reading.** "§ 19 Abs. 3 UStG" gave the exact token `para:19:ustg`; "§ 19 Absatz 3 UStG",
> "§ 233a Abs. 2a AO" and "§ 14 Absatz 1 Satz 8 UStG" did not. Now any chain of Absatz, Satz and
> Nummer with their numbers may stand between a paragraph and its law.
>
> **The golden set does not move**: no case changes rank for its document or its paragraph. Only four
> of its questions cite a law, and all four use a spelling that already worked. So the effect was
> measured with a probe, `python -m rag.eval.probe_references`: "Was regelt § 19 Abs. 3 UStG?" for
> each of the 168 statute Absätze, in four spellings. These are generated questions: they compare two
> versions of the tokenizer, they do not measure quality.
>
> | Right document first, of 168 | before | "Absatz" only | any chain (chosen) |
> |---|---|---|---|
> | § 19 Abs. 3 UStG | 160 | 161 | 154 |
> | § 19 Absatz 3 UStG | 109 | 154 | 154 |
> | § 19 Abs. 3 Satz 1 UStG | 119 | 119 | 154 |
> | § 19 Absatz 3 Satz 1 UStG | 107 | 107 | 154 |
>
> - *The cost.* With "Abs.", § 147 AO loses first place for its seven Absätze, to GoBD Rz. 159, which
>   cites it and is now recognised as doing so. The law stays among the 12 passages the model reads,
>   but the exact Absatz is among them 152 times instead of 157. The other three spellings gain
>   there: 145 → 153, 147 → 152 and 142 → 152.
> - *Not caused by this change, but found here.* § 14 UStG is never among those 12 for its seven
>   Absätze, before or after, in any spelling: the E-Rechnung letters cite it so often that they fill
>   the list. The right Absatz is first for only 43 to 47 of 168. The number after "Abs." is not part
>   of any token: one digit is too short to be a word, and the reference token stops at the law.

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.735 | 0.918 | 0.908 | 0.830 | 0.852 |
| random ranking (expected) | 98 | 0.039 | 0.115 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-py-before` | `bm25-py-absatz-only` | `bm25-py-references` |
|---|---|---|---|
| Hit@1 | 0.735 | 0.735 | 0.735 |
| MRR | 0.830 | 0.830 | 0.830 |
| Recall@5 | 0.908 | 0.908 | 0.908 |
| span Hit@1 | 0.337 | 0.337 | 0.337 |
| span MRR | 0.486 | 0.486 | 0.486 |
| span Recall@5 | 0.616 | 0.616 | 0.616 |
| chars in top 5 | 3,164 | 3,164 | 3,167 |
| chars in top 12 | 8,671 | 8,671 | 8,722 |
| client cases exposed@5 | 0.000 | 0.000 | 0.000 |
| client cases exposed@12 | 0.000 | 0.000 | 0.000 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. It must be zero for a run that filters by audience (ADR 0006). A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 78 | 0.692 | 0.910 | 0.904 | 0.803 | 0.830 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.500 | 0.750 | 0.625 | 0.661 | 0.682 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 82 | 0.720 | 0.927 | 0.909 | 0.823 | 0.847 |
| formal | 16 | 0.812 | 0.875 | 0.906 | 0.865 | 0.878 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. Each case was searched as its audience: for a client case, only public passages compete.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 88 | 0.739 | 0.943 | 0.926 | 0.840 | 0.864 |
| staff | 10 | 0.700 | 0.700 | 0.750 | 0.734 | 0.742 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q010 | answerable | Darf ich Papierrechnungen einscannen und das Original wegwerfen? | HGB-257, GoBD | UStG-14, GoBD, StBerG-2 |
| q012 | answerable | Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie? | HGB-257, AO-147 | AO-108, HGB-257, AO-149 |
| q019 | answerable | Warum wurde ausgerechnet ich per Zufall für eine frühere Abgabe ausgewählt? | AO-149 | GoBD, AO-149, E-Rechnung-2026 |
| q020 | answerable | Das Finanzamt hat meine Steuern geschätzt. Muss ich trotzdem noch eine Erklärung abgeben? | AO-149 | AO-152, UStG-18, AO-149 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, UStG-12, UStG-19 |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | UStG-14a, UStG-13b, E-Rechnung-2024 |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, UStG-13b, UStG-18 |
| q028 | multi_hop | Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen? | UStG-13b, UStG-19 | UStG-18, UStG-19, UStG-13b |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | GoBD, KANZLEI-ANNAHME-01, E-Rechnung-2024 |
| q044 | answerable | Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben. | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01 | E-Rechnung-2024, UStG-18, AO-152 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | EStG-7g, E-Rechnung-2024 |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-152, AO-108, AO-109 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, AO-149, GoBD |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, AO-108, AO-109 |
| q075 | answerable | Ich will nächstes Jahr eine neue Maschine für meinen Betrieb kaufen. Kann ich die Kosten schon dieses Jahr steuerlich berücksichtigen? | EStG-7g | EStG-7, EStG-7g, GoBD |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | E-Rechnung-2024, E-Rechnung-2026, KANZLEI-ANNAHME-01 |
| q080 | answerable | Reicht es, wenn ich Rechnungen, die per E-Mail als PDF kommen, ausdrucke und abhefte? | GoBD | E-Rechnung-2024, GoBD, UStG-14 |
| q081 | answerable | Muss ich die E-Mail aufheben, mit der mir eine Rechnung als Anhang geschickt wurde? | GoBD | E-Rechnung-2024, GoBD, E-Rechnung-2026 |
| q083 | answerable | Darf der Betriebsprüfer selbst Daten aus unserer Buchhaltungssoftware herunterladen? | GoBD | AO-147, GoBD, StBerG-2 |
| q086 | answerable | Muss ich die Zahlungsbestätigungen von meinem Zahlungsdienstleister aufbewahren? | GoBD | AO-147, HGB-257, GoBD |
| q088 | answerable | Ich darf meine Rechnungen noch auf Papier schreiben. Muss ich trotzdem E-Rechnungen empfangen können? | E-Rechnung-2024 | UStG-14, E-Rechnung-2024, GoBD |
| q089 | answerable | Ist eine PDF-Rechnung, die ich per E-Mail verschicke, eine E-Rechnung? | E-Rechnung-2024 | GoBD, E-Rechnung-2024, UStG-14 |
| q090 | answerable | Welche umsatzsteuerliche Folge hat ein Formatfehler in einer E-Rechnung? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, UStG-14a |
| q091 | answerable | Mein Kunde hat Skonto abgezogen. Muss ich die E-Rechnung berichtigen? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, UStG-15 |
| q092 | answerable | Bis wann darf ich in einer Endrechnung als E-Rechnung die Anzahlungen nur als Summe abziehen? | E-Rechnung-2026 | UStG-15, E-Rechnung-2026, EStG-7g |
| q094 | answerable | Ist es eine Ordnungswidrigkeit, wenn ich eine PDF-Rechnung schicke, obwohl ich eine E-Rechnung ausstellen müsste? | E-Rechnung-2026 | UStG-14, E-Rechnung-2026, E-Rechnung-2024 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **14.55** (q049: _Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **44 of 98** answerable questions (45%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
