# Retrieval eval — `rerank-header-header-averaged-cited`

- Date: 2026-12-22
- System: the best 30 of hybrid-scores-header-cited, reordered with BAAI/bge-reranker-v2-m3 as header-header-averaged-cited (rag/retrieval/rerank.py), each case searched as its audience
- Corpus version: d7ea9e2aefad (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.898 | 0.969 | 0.974 | 0.933 | 0.937 |
| random ranking (expected) | 98 | 0.039 | 0.115 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `hybrid-scores-text-cited` | `bm25-py` | `dense-text` | `rerank-header-header-averaged-cited` |
|---|---|---|---|---|
| Hit@1 | 0.837 | 0.735 | 0.714 | 0.898 |
| MRR | 0.901 | 0.830 | 0.819 | 0.933 |
| Recall@5 | 0.964 | 0.908 | 0.934 | 0.974 |
| span Hit@1 | 0.663 | 0.347 | 0.602 | 0.755 |
| span MRR | 0.768 | 0.494 | 0.698 | 0.836 |
| span Recall@5 | 0.813 | 0.637 | 0.738 | 0.857 |
| chars in top 5 | 5,260 | 3,178 | 6,937 | 7,357 |
| chars in top 12 | 12,374 | 8,608 | 15,300 | 15,624 |
| client cases exposed@5 | 0.000 | 0.000 | 0.000 | 0.000 |
| client cases exposed@12 | 0.000 | 0.000 | 0.000 | 0.000 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. It must be zero for a run that filters by audience (ADR 0006). A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 78 | 0.872 | 0.962 | 0.974 | 0.916 | 0.923 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 1.000 | 1.000 | 0.875 | 1.000 | 0.958 |

## Compared with the baselines

| Type | n | `hybrid-scores-text-cited` Hit@1 | `hybrid-scores-text-cited` MRR | `bm25-py` Hit@1 | `bm25-py` MRR | `dense-text` Hit@1 | `dense-text` MRR | `rerank-header-header-averaged-cited` Hit@1 | `rerank-header-header-averaged-cited` MRR |
|---|---|---|---|---|---|---|---|---|---|
| answerable | 78 | 0.808 | 0.884 | 0.692 | 0.803 | 0.731 | 0.832 | 0.872 | 0.916 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 0.500 | 0.562 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 | 0.600 | 0.775 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.750 | 0.833 | 0.500 | 0.661 | 0.750 | 0.833 | 1.000 | 1.000 |

A right document first for one of the two runs only:

Only `hybrid-scores-text-cited` (1):

- q068 (answerable): Ein Interessent ohne Mandat fragt am Telefon, ob er sein neues Auto von der Steuer absetzen kann. Was dürfen wir ihm sagen?

Only `rerank-header-header-averaged-cited` (7):

- q026 (answerable): Gilt Reverse Charge auch für Gebäudereinigung?
- q036 (answerable): Muss ich als neuer Mandant etwas vorab bezahlen?
- q066 (multi_hop): Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor?
- q069 (answerable): Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen?
- q081 (answerable): Muss ich die E-Mail aufheben, mit der mir eine Rechnung als Anhang geschickt wurde?
- q083 (answerable): Darf der Betriebsprüfer selbst Daten aus unserer Buchhaltungssoftware herunterladen?
- q086 (answerable): Muss ich die Zahlungsbestätigungen von meinem Zahlungsdienstleister aufbewahren?

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 82 | 0.902 | 0.963 | 0.976 | 0.934 | 0.937 |
| formal | 16 | 0.875 | 1.000 | 0.969 | 0.927 | 0.935 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. Each case was searched as its audience: for a client case, only public passages compete.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 88 | 0.898 | 0.966 | 0.977 | 0.933 | 0.937 |
| staff | 10 | 0.900 | 1.000 | 0.950 | 0.933 | 0.933 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | UStG-19a, UStG-19, KANZLEI-ONBOARD-01 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-19, E-Rechnung-2024, UStG-15 |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, E-Rechnung-2026, UStG-13b |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01, HGB-257 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | EStG-4, EStG-6, StBerG-57 |
| q059 | answerable | Bis zu welchem Betrag kann ich einen Laptop sofort abschreiben? | EStG-6 | EStG-7, EStG-6, EStG-7g |
| q068 | answerable | Ein Interessent ohne Mandat fragt am Telefon, ob er sein neues Auto von der Steuer absetzen kann. Was dürfen wir ihm sagen? | KANZLEI-ANNAHME-01 | UStG-18, UStG-15, KANZLEI-ANNAHME-01 |
| q075 | answerable | Ich will nächstes Jahr eine neue Maschine für meinen Betrieb kaufen. Kann ich die Kosten schon dieses Jahr steuerlich berücksichtigen? | EStG-7g | EStG-6, EStG-7, EStG-7g |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | E-Rechnung-2024, UStG-14, E-Rechnung-2026 |
| q090 | answerable | Welche umsatzsteuerliche Folge hat ein Formatfehler in einer E-Rechnung? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **-1.00** (q043: _Ich bin noch kein Mandant bei Ihnen. Können Sie mir schon jetzt sagen, ob ich mein neues Auto von der Steuer absetzen kann?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **41 of 98** answerable questions (42%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
