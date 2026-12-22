# Retrieval eval — `hybrid-scores-text-cited`

- Date: 2026-12-22
- System: BM25 and BAAI/bge-m3 (section text alone), 50 passages each, fused as scores-text-cited (rag/retrieval/hybrid.py), each case searched as its audience
- Corpus version: d7ea9e2aefad (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Reading

*Written by hand. The tables below are generated.* The fusion chosen in
`2026-12-22-hybrid-fusion.md`, which has the comparison of the candidates and the reasons.

- Better than each leg on every quality row of the headline table, and no internal passage, like both.
  Context is in between: the top 12 hold more text than BM25's and less than dense retrieval's.
- No type of question loses against BM25: exact references and false premises stay at 1.000, where
  dense retrieval alone had 0.500 and 0.600.
- The threshold section says 100% because a fused score is relative: the best passage of a question
  can reach 1.00 whether or not it answers it. It says even less about coverage than a BM25 score.

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.837 | 0.980 | 0.964 | 0.901 | 0.912 |
| random ranking (expected) | 98 | 0.039 | 0.115 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-py` | `dense-text` | `hybrid-scores-header-cited` | `hybrid-scores-text-cited` |
|---|---|---|---|---|
| Hit@1 | 0.735 | 0.714 | 0.816 | 0.837 |
| MRR | 0.830 | 0.819 | 0.887 | 0.901 |
| Recall@5 | 0.908 | 0.934 | 0.969 | 0.964 |
| span Hit@1 | 0.347 | 0.602 | 0.643 | 0.663 |
| span MRR | 0.494 | 0.698 | 0.763 | 0.768 |
| span Recall@5 | 0.637 | 0.738 | 0.842 | 0.813 |
| chars in top 5 | 3,178 | 6,937 | 4,931 | 5,260 |
| chars in top 12 | 8,608 | 15,300 | 11,813 | 12,374 |
| client cases exposed@5 | 0.000 | 0.000 | 0.000 | 0.000 |
| client cases exposed@12 | 0.000 | 0.000 | 0.000 | 0.000 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. It must be zero for a run that filters by audience (ADR 0006). A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 78 | 0.808 | 0.974 | 0.955 | 0.884 | 0.896 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.750 | 1.000 | 1.000 | 0.833 | 0.866 |

## Compared with the baselines

| Type | n | `bm25-py` Hit@1 | `bm25-py` MRR | `dense-text` Hit@1 | `dense-text` MRR | `hybrid-scores-header-cited` Hit@1 | `hybrid-scores-header-cited` MRR | `hybrid-scores-text-cited` Hit@1 | `hybrid-scores-text-cited` MRR |
|---|---|---|---|---|---|---|---|---|---|
| answerable | 78 | 0.692 | 0.803 | 0.731 | 0.832 | 0.782 | 0.867 | 0.808 | 0.884 |
| exact_ref | 4 | 1.000 | 1.000 | 0.500 | 0.562 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 0.600 | 0.775 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.500 | 0.661 | 0.750 | 0.833 | 0.750 | 0.833 | 0.750 | 0.833 |

A right document first for one of the two runs only:

Only `bm25-py` (3):

- q006 (answerable): Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das?
- q036 (answerable): Muss ich als neuer Mandant etwas vorab bezahlen?
- q059 (answerable): Bis zu welchem Betrag kann ich einen Laptop sofort abschreiben?

Only `hybrid-scores-text-cited` (13):

- q010 (answerable): Darf ich Papierrechnungen einscannen und das Original wegwerfen?
- q012 (answerable): Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie?
- q019 (answerable): Warum wurde ausgerechnet ich per Zufall für eine frühere Abgabe ausgewählt?
- q020 (answerable): Das Finanzamt hat meine Steuern geschätzt. Muss ich trotzdem noch eine Erklärung abgeben?
- q028 (multi_hop): Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen?
- q044 (answerable): Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben.
- q046 (answerable): Wir haben eine Frist verpasst. Was passiert jetzt intern?
- q080 (answerable): Reicht es, wenn ich Rechnungen, die per E-Mail als PDF kommen, ausdrucke und abhefte?
- q088 (answerable): Ich darf meine Rechnungen noch auf Papier schreiben. Muss ich trotzdem E-Rechnungen empfangen können?
- q089 (answerable): Ist eine PDF-Rechnung, die ich per E-Mail verschicke, eine E-Rechnung?
- q091 (answerable): Mein Kunde hat Skonto abgezogen. Muss ich die E-Rechnung berichtigen?
- q092 (answerable): Bis wann darf ich in einer Endrechnung als E-Rechnung die Anzahlungen nur als Summe abziehen?
- q094 (answerable): Ist es eine Ordnungswidrigkeit, wenn ich eine PDF-Rechnung schicke, obwohl ich eine E-Rechnung ausstellen müsste?

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 82 | 0.841 | 0.976 | 0.957 | 0.902 | 0.909 |
| formal | 16 | 0.812 | 1.000 | 1.000 | 0.896 | 0.925 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. Each case was searched as its audience: for a client case, only public passages compete.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 88 | 0.841 | 0.977 | 0.960 | 0.903 | 0.911 |
| staff | 10 | 0.800 | 1.000 | 1.000 | 0.883 | 0.917 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | UStG-19a, UStG-19, KANZLEI-ONBOARD-01 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, UStG-19, UStG-14a |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | UStG-14a, EStG-6, UStG-13b |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, UStG-13b, UStG-18 |
| q036 | answerable | Muss ich als neuer Mandant etwas vorab bezahlen? | KANZLEI-HONORAR-01, KANZLEI-ONBOARD-01 | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01, KANZLEI-HONORAR-01 |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | KANZLEI-ANNAHME-01, GoBD, KANZLEI-ONBOARD-01 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | E-Rechnung-2024, EStG-7g, KANZLEI-ONBOARD-01 |
| q059 | answerable | Bis zu welchem Betrag kann ich einen Laptop sofort abschreiben? | EStG-6 | EStG-7, EStG-6, AO-152 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, AO-149, KANZLEI-ONBOARD-01 |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, KANZLEI-FRIST-01, AO-108 |
| q075 | answerable | Ich will nächstes Jahr eine neue Maschine für meinen Betrieb kaufen. Kann ich die Kosten schon dieses Jahr steuerlich berücksichtigen? | EStG-7g | EStG-7, EStG-6, EStG-7g |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | E-Rechnung-2024, UStG-14, UStG-14a |
| q081 | answerable | Muss ich die E-Mail aufheben, mit der mir eine Rechnung als Anhang geschickt wurde? | GoBD | E-Rechnung-2024, GoBD, E-Rechnung-2026 |
| q083 | answerable | Darf der Betriebsprüfer selbst Daten aus unserer Buchhaltungssoftware herunterladen? | GoBD | AO-147, GoBD, HGB-257 |
| q086 | answerable | Muss ich die Zahlungsbestätigungen von meinem Zahlungsdienstleister aufbewahren? | GoBD | HGB-257, GoBD, AO-147 |
| q090 | answerable | Welche umsatzsteuerliche Folge hat ein Formatfehler in einer E-Rechnung? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, GoBD |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **1.00** (q041: _Ich bin neu bei Ihnen und habe in drei Wochen eine Frist beim Finanzamt. Was passiert jetzt?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **98 of 98** answerable questions (100%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
