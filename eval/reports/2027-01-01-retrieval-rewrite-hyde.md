# Retrieval eval — `rewrite-hyde`

- Date: 2027-01-01
- System: the question and its hyde rewrite searched with hybrid-scores-header-cited, the best 30 together reordered as rerank-header-header-averaged-cited (rag/retrieval/rewriting.py), each case searched as its audience
- Corpus version: d7ea9e2aefad (30 documents, 474 sections)
- Cases: 98 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 98 | 0.888 | 0.990 | 0.974 | 0.937 | 0.941 |
| random ranking (expected) | 98 | 0.039 | 0.115 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `rerank-header-header-averaged-cited` | `rewrite-hyde` |
|---|---|---|
| Hit@1 | 0.898 | 0.888 |
| MRR | 0.933 | 0.937 |
| Recall@5 | 0.974 | 0.974 |
| span Hit@1 | 0.755 | 0.745 |
| span MRR | 0.836 | 0.835 |
| span Recall@5 | 0.857 | 0.876 |
| chars in top 5 | 7,357 | 6,951 |
| chars in top 12 | 15,624 | 14,843 |
| client cases exposed@5 | 0.000 | 0.000 |
| client cases exposed@12 | 0.000 | 0.000 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. It must be zero for a run that filters by audience (ADR 0006). A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 78 | 0.872 | 0.987 | 0.974 | 0.927 | 0.933 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 0.750 | 1.000 | 0.875 | 0.875 | 0.847 |

## Compared with the baselines

| Type | n | `rerank-header-header-averaged-cited` Hit@1 | `rerank-header-header-averaged-cited` MRR | `rewrite-hyde` Hit@1 | `rewrite-hyde` MRR |
|---|---|---|---|---|---|
| answerable | 78 | 0.872 | 0.916 | 0.872 | 0.927 |
| exact_ref | 4 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 10 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 4 | 1.000 | 1.000 | 0.750 | 0.875 |

A right document first for one of the two runs only:

Only `rerank-header-header-averaged-cited` (2):

- q046 (answerable): Wir haben eine Frist verpasst. Was passiert jetzt intern?
- q066 (multi_hop): Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor?

Only `rewrite-hyde` (1):

- q039 (answerable): Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen?

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 82 | 0.902 | 0.988 | 0.976 | 0.942 | 0.945 |
| formal | 16 | 0.812 | 1.000 | 0.969 | 0.906 | 0.916 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. Each case was searched as its audience: for a client case, only public passages compete.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 88 | 0.909 | 0.989 | 0.977 | 0.946 | 0.949 |
| staff | 10 | 0.700 | 1.000 | 0.950 | 0.850 | 0.865 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | UStG-19a, UStG-19, KANZLEI-ONBOARD-01 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, UStG-13b, UStG-14a |
| q027 | answerable | Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen? | UStG-13b | UStG-19, UStG-13b, E-Rechnung-2026 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | StBerG-57, EStG-4, EStG-6 |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-152, KANZLEI-FRIST-01, AO-109 |
| q059 | answerable | Bis zu welchem Betrag kann ich einen Laptop sofort abschreiben? | EStG-6 | EStG-7, EStG-6, EStG-7g |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, KANZLEI-ONBOARD-01, AO-149 |
| q068 | answerable | Ein Interessent ohne Mandat fragt am Telefon, ob er sein neues Auto von der Steuer absetzen kann. Was dürfen wir ihm sagen? | KANZLEI-ANNAHME-01 | UStG-15, KANZLEI-ANNAHME-01, UStG-18 |
| q075 | answerable | Ich will nächstes Jahr eine neue Maschine für meinen Betrieb kaufen. Kann ich die Kosten schon dieses Jahr steuerlich berücksichtigen? | EStG-7g | EStG-7, EStG-6, EStG-7g |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | UStG-14, E-Rechnung-2024, UStG-14a |
| q090 | answerable | Welche umsatzsteuerliche Folge hat ein Formatfehler in einer E-Rechnung? | E-Rechnung-2024 | E-Rechnung-2026, E-Rechnung-2024, UStG-14 |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **-1.00** (q043: _Ich bin noch kein Mandant bei Ihnen. Können Sie mir schon jetzt sagen, ob ich mein neues Auto von der Steuer absetzen kann?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **44 of 98** answerable questions (45%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
