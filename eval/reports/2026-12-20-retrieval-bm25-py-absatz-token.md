# Retrieval eval — `bm25-py-absatz-token`

- Date: 2026-12-20
- System: Python BM25, each case searched as its audience; the Absatz number in the reference tokens
- Corpus version: d7ea9e2aefad (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

> **Reading.** "§ 19 Abs. 3 UStG" gave `para:19` and `para:19:ustg`: BM25 could not tell Abs. 3 from
> Abs. 4. It now also gives `para:19:3` and `para:19:ustg:3`. Existing tokens are all kept; 340 of
> the indexed texts and questions gained some.
>
> **Probe** (`python -m rag.eval.probe_references`): "Was regelt § 19 Abs. 3 UStG?" for each of the
> 168 statute Absätze, as a client, before → after. The last spelling is new in the probe.
>
> | Spelling | document first | Absatz first | document in 12 | Absatz in 12 |
> |---|---|---|---|---|
> | Abs. 3 | 154 → 162 | 46 → 160 | 161 → 168 | 152 → 168 |
> | Absatz 3 | 154 → 161 | 47 → 159 | 161 → 168 | 153 → 168 |
> | Abs. 3 Satz 1 | 154 → 162 | 43 → 160 | 161 → 168 | 152 → 168 |
> | Absatz 3 Satz 1 | 154 → 160 | 43 → 159 | 161 → 168 | 152 → 168 |
> | Abs. 3, no law | 134 → 153 | 43 → 151 | 161 → 168 | 143 → 166 |
>
> These questions are generated, and each section's indexed citation is the very reference asked
> for, so a high score is expected: the probe shows that looking up a citation works, not that
> answers are better.
>
> **Golden set.** Document metrics do not move. At section level nine cases change rank, four up and
> five down. The one that matters is q023, "Was regelt § 149 Abs. 4 AO?": 6th → 1st. The two other
> questions that cite an Absatz already had it first. The remaining eight cite nothing and shift by
> one or two places, most likely because the new tokens make citing passages longer, and BM25 counts
> length against a passage. The worst is q017, 3rd → 5th. With 98 cases this is too small to claim
> as a gain or a loss.
>
> **Why two tokens.** Measured on the first spelling, right Absatz first: only the token with the law
> 146, only the one without 151, both 160. Statutes cite themselves without naming the law ("§ 15
> Absatz 4a"), and the StBerG is not among the recognised laws.
>
> **What remains.** § 14 UStG is now always among the 12 passages the model reads (it never was), but
> for Abs. 1 to 4 an E-Rechnung letter that cites the Absatz still comes first; likewise the GoBD for
> § 147 Abs. 2 and 6 AO. Lists and ranges ("§§ 14, 14a UStG", "Absatz 3 und 4") give only their first
> number. A reference without its law can match the same numbers in another law.

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.735 | 0.918 | 0.908 | 0.830 | 0.852 |
| random ranking (expected) | 98 | 0.039 | 0.115 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-py-before` | `bm25-py-absatz-token` |
|---|---|---|
| Hit@1 | 0.735 | 0.735 |
| MRR | 0.830 | 0.830 |
| Recall@5 | 0.908 | 0.908 |
| span Hit@1 | 0.337 | 0.347 |
| span MRR | 0.486 | 0.494 |
| span Recall@5 | 0.616 | 0.637 |
| chars in top 5 | 3,167 | 3,178 |
| chars in top 12 | 8,722 | 8,608 |
| client cases exposed@5 | 0.000 | 0.000 |
| client cases exposed@12 | 0.000 | 0.000 |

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

Highest top-1 score among refusal cases: **14.51** (q049: _Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **43 of 98** answerable questions (44%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
