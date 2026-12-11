> **Sentence numbers ("Satz") in the statutes.** The 13 statutes now carry the number of every
> sentence of a multi-sentence Absatz as printed law does, a superscript glued to its first word
> ("(3) ¹Ein Unternehmer … ²Der Verzicht …"): 83 of 122 statute sections, 306 sentences. Each
> chunk lists where its sentences sit (`sentences` in Python, `saetze` in `corpus.json`), so a
> passage can be cited as "§ 19 Abs. 3 Satz 2 UStG". Chunks stay Absätze: ids, spans and the
> golden set are unchanged. Same index weights. "Before" is the corpus of PR #12 (glued plain
> digits in the four dejure copies, no numbers in the nine imported statutes), "after" is this
> branch. Rankings in `eval/runs/`, not committed.
>
> **Where the numbers come from.** The four dejure.org copies had them as plain digits ("1Ein"),
> now superscripts. The gesetze-im-internet.de pages number sentences in the EStG and inside
> list items of every statute (`<sup class="Rec">`); the importer used to drop them and now keeps
> them. Everything else is numbered by hand-written rules in `rag/ingest/sentences.py`
> (abbreviations, ordinals such as "zum 10. Tag", brackets, numbered lists, lines indented under
> a list item). Measured against two references: the numbers the sources print (dejure copies,
> EStG pages: every section agrees) and dejure.org's numbering of the six statutes whose numbers
> the rules wrote (67 Absätze, 66 agree). The one difference, § 15 Abs. 3 UStG, is dejure's: on
> the official page "Satz 1 gilt nicht …" follows the list, outside it, so it is Satz 2 of the
> Absatz; dejure counts it as Satz 2 of Nummer 2. `tests/test_sentences.py` pins both checks.
>
> | | before | after |
> |---|---|---|
> | Hit@1 | 0.679 | **0.690** |
> | Hit@3 | 0.929 | 0.929 |
> | Recall@5 | **0.917** | 0.911 |
> | MRR | 0.800 | **0.808** |
> | nDCG@10 | 0.827 | **0.832** |
> | span Hit@1 | 0.345 | **0.357** |
> | span MRR | 0.480 | **0.484** |
> | span Recall@5 | **0.609** | 0.597 |
>
> **Why anything moves.** For the nine imported statutes the tokens are the same: a superscript
> is not an ASCII digit, so the tokenizer splits on it and the words around it are unchanged. In
> the four dejure copies, "1Gesamtumsatz" was one token, "1gesamtumsatz", that no question
> contains; now it is "gesamtumsatz". Seven cases move. Gains: q006 (*Kleinunternehmer aus
> Österreich*) now ranks § 19 Abs. 5 first (Hit@1), q051 (*Buchungsbelege zehn Jahre?*) ranks
> § 257 Abs. 4 first (span Hit@1), q003 span 8 → 7. Losses: q004 (*Verkauf des Firmenwagens*)
> span 4 → 6, q027 and q040 their second expected document 3 → 4, q066 19 → 20. The demo
> questions keep their top passages; the refusal threshold row is unchanged (55%). A small, mixed
> effect: the point of this change is citation precision, which BM25 cannot measure; the span
> metrics stay at Absatz level until the golden set cites sentences.

# Retrieval eval — `bm25-ts`

- Date: 2026-12-06
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-06 (20 documents, 428 sections)
- Cases: 84 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 84 | 0.690 | 0.929 | 0.911 | 0.808 | 0.832 |
| random ranking (expected) | 84 | 0.055 | 0.164 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-ts` |
|---|---|
| Hit@1 | 0.690 |
| MRR | 0.808 |
| Recall@5 | 0.911 |
| span Hit@1 | 0.357 |
| span MRR | 0.484 |
| span Recall@5 | 0.597 |
| chars in top 5 | 3,209 |
| chars in top 12 | 8,797 |
| client cases exposed@5 | 0.161 |
| client cases exposed@12 | 0.253 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 68 | 0.632 | 0.926 | 0.904 | 0.775 | 0.807 |
| exact_ref | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 8 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 3 | 0.667 | 0.667 | 0.667 | 0.722 | 0.686 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 71 | 0.676 | 0.930 | 0.908 | 0.800 | 0.826 |
| formal | 13 | 0.769 | 0.923 | 0.923 | 0.846 | 0.867 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 75 | 0.693 | 0.933 | 0.913 | 0.813 | 0.837 |
| staff | 9 | 0.667 | 0.889 | 0.889 | 0.759 | 0.793 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q003 | answerable | Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle? | UStG-19 | HGB-257, UStG-19, GoBD |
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
