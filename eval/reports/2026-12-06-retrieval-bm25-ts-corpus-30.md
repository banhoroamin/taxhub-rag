> **Corpus to 30 sources.** Ten statutes from gesetze-im-internet.de: §§ 12, 19a UStG (tax
> rates; the EU-wide Kleinunternehmer procedure), § 7 EStG (AfA), §§ 108, 109, 147, 355 AO
> (deadlines, extensions, retention, objection deadline), §§ 2, 3, 57 StBerG (who may give tax
> advice, professional duties: the law behind the refusal path). 20 → 30 documents, 428 → 474
> sections. Aliases written by hand. Same index weights. q097–q110 are new, all
> `reviewed: false`. "Before" is the corpus of PR #14 (20 documents) with this golden set;
> "after" is this branch. Rankings in `eval/runs/`, not committed.
>
> | | before (20 docs) | **after (30 docs)** |
> |---|---|---|
> | 84 old graded cases: Hit@1 | **0.690** (58) | 0.667 (56) |
> | 84 old graded cases: MRR | **0.808** | 0.787 |
> | 84 old graded cases: span Hit@1 | **0.357** (30) | 0.345 (29) |
> | 14 new cases (q097–q110): Hit@1 / MRR | – (not in corpus) | 1.000 / 1.000 (14) |
> | 14 new cases: span Hit@1 | – | 0.286 (4) |
> | all graded cases: Hit@1 / MRR | 0.690 / 0.808 (84) | 0.714 / 0.818 (98) |
>
> **Read the new-case row with care.** The same session wrote the aliases of the ten statutes
> and the fourteen questions, so the document row is optimistic: it shows that each new source is
> reachable, not how well BM25 finds it for questions nobody tuned it for. The span row is the
> honest one: the right Absatz is first for 4 of 14, because a document's aliases are indexed
> with every one of its sections, so they lift the document, not the Absatz (q101: "degressiv
> abschreiben" ranks § 7 Abs. 5a first, the answer is Abs. 2).
>
> **A negative result on the old cases, written down.** Net two first places lost (five lost,
> two gained), the same pattern as every corpus expansion so far:
>
> - **q075** (*eine neue Maschine kaufen*, Investitionsabzugsbetrag, § 7g EStG) → § 7 EStG Abs. 1.
>   The two statutes share their vocabulary (Wirtschaftsgüter, Anschaffung, Absetzung): a lexical
>   distractor with a real legal neighbour.
> - **q010** (*Papierrechnungen einscannen*) → § 14 Abs. 5 UStG, **q018** (*vorzeitig
>   angefordert*) → KANZLEI-FRIST-01 2.3, **q028** (*Handwerker aus Polen*) → § 18 Abs. 4g UStG.
>   None of them is ranked first by a new document: ten documents change the collection
>   statistics (how rare a word is), and close ties flip.
> - **q003** (*wie lange gebunden*) and **q076** (*ab wann Zinsen*) gained.
> - Span level: q051 (*Buchungsbelege zehn Jahre?*) ranks HGB-257 Abs. 2 above Abs. 4 (loss).
>
> **No label change was needed on the old cases.** § 147 AO also answers the six retention
> questions labelled with § 257 HGB alone (q009, q011, q012, q014, q051, q064: the same periods
> for tax purposes). BM25 still ranks § 257 HGB first for five of them. q012 (*wann beginnt
> die Aufbewahrungsfrist*) was a miss before and stays one (§ 149 AO then, § 108 AO now); § 147
> Abs. 4 AO answers it, but is not in the top 3 either. So the labels decide no score today. They
> stay as reviewed; adding § 147 AO to their `expected_docs` is the owner's decision.
>
> **Refusal threshold.** A score threshold strict enough to refuse every out-of-corpus question
> would now refuse 45% of answerable questions (55% before): the argument against a threshold
> (CLAUDE.md) holds. No out-of-corpus case became answerable: none of the new statutes covers an
> employment contract, a speeding fine, the 2026 basic allowance or a reporting system that does
> not exist yet (q054, q055, q060, q096).
>
> **Sentence numbers (ADR 0010) checked before they entered the corpus.** § 7 EStG prints its own;
> the other nine were numbered by the importer's rules. Against dejure.org's numbering, all 47
> Absätze of the ten statutes agree (`tests/test_sentences.py` now checks 114 Absätze of 16
> statutes). § 7 Abs. 5 EStG holds a table of old depreciation rates; the HTML reader used to glue
> its cells ("7 Jahrenjeweils 5 Prozent") and now writes each row as one line. The nine statutes
> imported before were re-imported to check that fix: unchanged, byte for byte.

# Retrieval eval — `bm25-ts`

- Date: 2026-12-06
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-06 (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 14

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.714 | 0.918 | 0.908 | 0.818 | 0.842 |
| random ranking (expected) | 98 | 0.037 | 0.110 | | | |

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
| answerable | 78 | 0.667 | 0.910 | 0.904 | 0.788 | 0.818 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.500 | 0.750 | 0.625 | 0.661 | 0.682 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 82 | 0.695 | 0.927 | 0.909 | 0.808 | 0.835 |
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
| q012 | answerable | Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie? | HGB-257 | AO-108, HGB-257, AO-149 |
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
