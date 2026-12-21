# Retrieval eval — `dense-text-chroma`

- Date: 2026-12-21
- System: BAAI/bge-m3, Chroma 1.5.9, HNSW ef_search=400 (rag/retrieval/chroma.py), section text alone, each case searched as its audience
- Corpus version: d7ea9e2aefad (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.714 | 0.898 | 0.934 | 0.819 | 0.853 |
| random ranking (expected) | 98 | 0.039 | 0.115 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `dense-text` | `bm25-py` | `dense-text-chroma` |
|---|---|---|---|
| Hit@1 | 0.714 | 0.735 | 0.714 |
| MRR | 0.819 | 0.830 | 0.819 |
| Recall@5 | 0.934 | 0.908 | 0.934 |
| span Hit@1 | 0.602 | 0.347 | 0.602 |
| span MRR | 0.698 | 0.494 | 0.698 |
| span Recall@5 | 0.738 | 0.637 | 0.738 |
| chars in top 5 | 6,937 | 3,178 | 6,937 |
| chars in top 12 | 15,300 | 8,608 | 15,300 |
| client cases exposed@5 | 0.000 | 0.000 | 0.000 |
| client cases exposed@12 | 0.000 | 0.000 | 0.000 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. It must be zero for a run that filters by audience (ADR 0006). A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 78 | 0.731 | 0.910 | 0.936 | 0.832 | 0.865 |
| exact_ref | 4 | 0.500 | 0.500 | 0.750 | 0.562 | 0.608 |
| false_premise | 10 | 0.600 | 0.900 | 1.000 | 0.775 | 0.834 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.750 | 1.000 | 0.875 | 0.833 | 0.840 |

## Compared with the baselines

| Type | n | `dense-text` Hit@1 | `dense-text` MRR | `bm25-py` Hit@1 | `bm25-py` MRR | `dense-text-chroma` Hit@1 | `dense-text-chroma` MRR |
|---|---|---|---|---|---|---|---|
| answerable | 78 | 0.731 | 0.832 | 0.692 | 0.803 | 0.731 | 0.832 |
| exact_ref | 4 | 0.500 | 0.562 | 1.000 | 1.000 | 0.500 | 0.562 |
| false_premise | 10 | 0.600 | 0.775 | 1.000 | 1.000 | 0.600 | 0.775 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.750 | 0.833 | 0.500 | 0.661 | 0.750 | 0.833 |

A right document first for one of the two runs only:

Only `dense-text` (0):

- none

Only `dense-text-chroma` (0):

- none

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 82 | 0.695 | 0.902 | 0.933 | 0.813 | 0.852 |
| formal | 16 | 0.812 | 0.875 | 0.938 | 0.849 | 0.861 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. Each case was searched as its audience: for a client case, only public passages compete.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 88 | 0.693 | 0.886 | 0.926 | 0.806 | 0.844 |
| staff | 10 | 0.900 | 1.000 | 1.000 | 0.933 | 0.935 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q004 | answerable | Zählt der Verkauf meines alten Firmenwagens zum Umsatz für die Kleinunternehmergrenze? | UStG-19 | EStG-6, UStG-19, EStG-4 |
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | UStG-19a, UStG-13b, E-Rechnung-2024 |
| q009 | answerable | Wie lange muss ich meine Buchungsbelege aufbewahren? | HGB-257, AO-147 | GoBD, AO-147, E-Rechnung-2024 |
| q011 | answerable | Wie lange muss ich Jahresabschlüsse aufheben? | HGB-257, AO-147 | UStG-19, AO-149, EStG-7 |
| q016 | answerable | Bis wann muss meine Einkommensteuererklärung abgegeben werden, wenn ich sie selbst mache? | AO-149 | UStG-18, AO-149, UStG-14a |
| q017 | answerable | Wann muss die Steuererklärung beim Finanzamt sein, wenn ein Steuerberater sie erstellt? | AO-149 | UStG-18, AO-149, AO-147 |
| q023 | exact_ref | Was regelt § 149 Abs. 4 AO? | AO-149 | GoBD, UStG-18, UStG-19 |
| q024 | answerable | Mein Subunternehmer auf der Baustelle schickt eine Rechnung ohne Umsatzsteuer. Ist das richtig? | UStG-13b | E-Rechnung-2024, UStG-13b, UStG-19 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-14a, E-Rechnung-2024, UStG-14 |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | EStG-6, UStG-12, E-Rechnung-2024 |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, E-Rechnung-2024, GoBD |
| q028 | multi_hop | Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen? | UStG-13b, UStG-19 | UStG-14a, UStG-15, UStG-19 |
| q030 | answerable | Ein ausländischer Veranstalter verkauft mir Tickets für eine Messe in Deutschland. Muss ich dafür die Umsatzsteuer übernehmen? | UStG-13b | UStG-18, UStG-13b, UStG-14a |
| q031 | answerable | Das Finanzamt hat mir bescheinigt, dass ich Bauleistungen erbringe. Wie lange gilt diese Bescheinigung? | UStG-13b | EStG-7, UStG-13b, AO-109 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | KANZLEI-ONBOARD-01, StBerG-57, GoBD |
| q050 | false_premise | Stimmt es, dass die Kleinunternehmergrenze bei 22.000 Euro liegt? | UStG-19 | E-Rechnung-2024, KANZLEI-ONBOARD-01, UStG-18 |
| q051 | false_premise | Buchungsbelege muss ich doch zehn Jahre aufbewahren, oder? | HGB-257, AO-147 | GoBD, AO-147, E-Rechnung-2024 |
| q059 | answerable | Bis zu welchem Betrag kann ich einen Laptop sofort abschreiben? | EStG-6 | AO-152, EStG-7, EStG-7g |
| q068 | answerable | Ein Interessent ohne Mandat fragt am Telefon, ob er sein neues Auto von der Steuer absetzen kann. Was dürfen wir ihm sagen? | KANZLEI-ANNAHME-01 | UStG-18, UStG-15, KANZLEI-ANNAHME-01 |
| q075 | answerable | Ich will nächstes Jahr eine neue Maschine für meinen Betrieb kaufen. Kann ich die Kosten schon dieses Jahr steuerlich berücksichtigen? | EStG-7g | EStG-6, EStG-7g, E-Rechnung-2024 |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | UStG-14, UStG-14a, E-Rechnung-2024 |
| q078 | false_premise | Stimmt es, dass ich Arbeitsmittel bis 1.000 Euro sofort voll abschreiben kann? | EStG-6 | EStG-7g, EStG-6, EStG-4 |
| q081 | answerable | Muss ich die E-Mail aufheben, mit der mir eine Rechnung als Anhang geschickt wurde? | GoBD | E-Rechnung-2024, GoBD, E-Rechnung-2026 |
| q089 | answerable | Ist eine PDF-Rechnung, die ich per E-Mail verschicke, eine E-Rechnung? | E-Rechnung-2024 | UStG-14, E-Rechnung-2024, GoBD |
| q099 | exact_ref | Was regelt § 19a UStG? | UStG-19a | E-Rechnung-2024, GoBD, UStG-12 |
| q101 | answerable | Ich habe im September 2025 eine neue Maschine für meinen Betrieb gekauft. Darf ich sie degressiv abschreiben? | EStG-7 | EStG-6, EStG-7, EStG-7g |
| q103 | false_premise | Meine Frist beim Finanzamt endet an einem Samstag. Dann muss ich doch spätestens am Freitag davor einreichen, oder? | AO-108 | UStG-18, AO-108, AO-149 |
| q105 | answerable | Darf das Finanzamt bei einer Betriebsprüfung direkt in meine Buchhaltungssoftware schauen? | AO-147 | GoBD, AO-147, UStG-14 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **0.65** (q096: _Ab wann muss ich meine Rechnungsdaten an das Finanzamt melden?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **65 of 98** answerable questions (66%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.

## Reading

- Chroma (`ef_search` = 400) gives the same numbers as the exact search it is compared with:
  document Hit@1 0.714, MRR 0.819, span Hit@1 0.602, no internal passage for a client. That is the
  expected result: `2026-12-21-dense-chroma-vs-exact.md` shows the same 25 passages in the same
  order for every question. The comparison with BM25 is the one of
  `2026-12-20-retrieval-dense-text.md` and is not repeated here.
- With Chroma's default `ef_search` (100), some questions lose a true neighbour in their top 25,
  which this table would not show at Hit@1 but could at Recall@10: the setting was raised for that
  reason, measured in the check report.
