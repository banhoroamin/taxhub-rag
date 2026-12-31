# Find with windows, cite with sections: 2026-12-31

A window is a piece of a document of fixed size, cut without regard to its sections. The candidates search in windows and answer with sections. `replace`: the windows decide alone. `documents`: the windows choose the document, today's ranking the paragraph. `averaged`: a section's score today and that of its best window count half each. 98 golden questions; 168 generated questions that ask for a paragraph by its number; 59 golden questions with the section named. Produced by `make eval-windows`.

## The stages

Questions with a right document first, of 98: searched in sections, and in windows by their size in characters. The hybrid is the one the reranker starts from, `scores-header-cited`; the reranker reads its best 30.

| | sections | 720 | 2,000 |
|---|---:|---:|---:|
| BM25 | 72 | 71 | 72 |
| dense | 67 | 69 | 71 |
| hybrid | 80 | 78 | 80 |
| reranked | 88 | 87 | 90 |

## The candidates

Windows of 720 characters, against today's ranking on sections. Counts are questions with the right one first, unless the column says otherwise.

| | Document (of 98) | Paragraph (of 98) | Paragraph MRR | Expected paragraphs in first 6 (of 141) | in first 12 | `exact_ref` (of 4) | Probe document (of 168) | Probe paragraph (of 168) | Section named, paragraph (of 59) | Characters in 6 | in 12 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `header-header-averaged-cited` | 88 | 74 | 0.836 | 120 | 127 | 4 | 162 | 160 | 55 | 8,657 | 15,624 |
| `replace` | 87 | 65 | 0.764 | 114 | 126 | 4 | 162 | 160 | 55 | 5,964 | 11,754 |
| `documents` | 87 | 75 | 0.831 | 117 | 124 | 4 | 162 | 160 | 55 | 6,966 | 13,571 |
| `averaged` | 87 | 72 | 0.817 | 123 | 130 | 4 | 162 | 160 | 55 | 7,282 | 13,505 |

## The rule, applied

Fixed before the measurement:

1. No loss on references: none of the four reference counts is lower than today.
2. Worth a second index and a second reading by the reranker: the right document first for at least 3 more questions, or the right paragraph first for at least 3 more. And none of these is lower: right documents first, right paragraphs first, paragraph MRR, expected paragraphs among the first 6 and among the first 12.
3. From the simplest: a later candidate replaces the current choice only with at least 3 more right documents first or 3 more right paragraphs first, and with neither of the two lower.
4. None left: the search stays on sections.

Each candidate:

- `replace` is out. Fails 2: -1 documents first and -9 paragraphs first, 3 more of one needed; documents first 87 instead of 88; paragraphs first 65 instead of 74; MRR 0.764 instead of 0.836; found in first 6: 114 instead of 120; found in first 12: 126 instead of 127.
- `documents` is out. Fails 2: -1 documents first and +1 paragraphs first, 3 more of one needed; documents first 87 instead of 88; MRR 0.831 instead of 0.836; found in first 6: 117 instead of 120; found in first 12: 124 instead of 127.
- `averaged` is out. Fails 2: -1 documents first and -2 paragraphs first, 3 more of one needed; documents first 87 instead of 88; paragraphs first 72 instead of 74; MRR 0.817 instead of 0.836.

**Chosen: none, the search stays on sections.**

The sign test below says how often chance alone would give a difference at least this large, if a changed question were as likely to gain as to lose. For 3 gained and none lost: p = 0.25.

## `replace` against today's ranking

- Document gained (2): q039, q068
- Document lost (3): q024, q066, q081
- Paragraph gained (4): q014, q039, q068, q085
- Paragraph lost (13): q002, q007, q011, q012, q015, q017, q024, q050, q066, q081, q083, q087, q103
- Sign test: p = 1.00 for the document, p = 0.05 for the paragraph

## `documents` against today's ranking

- Document gained (2): q039, q068
- Document lost (3): q024, q066, q081
- Paragraph gained (5): q009, q014, q039, q051, q068
- Paragraph lost (4): q012, q024, q066, q081
- Sign test: p = 1.00 for the document, p = 1.00 for the paragraph

## `averaged` against today's ranking

- Document gained (2): q039, q068
- Document lost (3): q066, q081, q095
- Paragraph gained (4): q014, q039, q068, q085
- Paragraph lost (6): q011, q050, q066, q081, q083, q095
- Sign test: p = 1.00 for the document, p = 0.75 for the paragraph

## Questions whose document is wrong today (10)

The first section of each ranking, and the first window in the windows' ranking that stands for it. `documents` takes only the document from the windows: no window there means that they chose the document, but none of them stands for that very section.

- q006 "Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das?", expected UStG-19#abs4, UStG-19#abs1
  - today: UStG-19a#abs1
  - `replace`: UStG-19a#abs1, wrong document, found by UStG-19a#w1
  - `documents`: UStG-19a#abs1, wrong document, found by UStG-19a#w1
  - `averaged`: UStG-19a#abs1, wrong document, found by UStG-19a#w1
- q025 "Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer?", expected UStG-13b#abs1, UStG-13b#abs5, UStG-13b#abs7
  - today: UStG-19#abs1
  - `replace`: UStG-14#abs2, wrong document, found by UStG-14#w4
  - `documents`: UStG-14#abs7, wrong document, found by UStG-14#w14
  - `averaged`: UStG-15#abs1, wrong document, found by UStG-15#w1
- q027 "Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen?", expected UStG-13b#abs2, UStG-13b#abs5
  - today: UStG-19#abs1
  - `replace`: UStG-19#abs1, wrong document, found by UStG-19#w1
  - `documents`: UStG-19#abs1, wrong document, found by UStG-19#w1
  - `averaged`: UStG-19#abs1, wrong document, found by UStG-19#w1
- q039 "Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen?", expected KANZLEI-ONBOARD-01#4.1, KANZLEI-ONBOARD-01#4.2
  - today: KANZLEI-ANNAHME-01#1.4
  - `replace`: KANZLEI-ONBOARD-01#4.2, right paragraph, found by KANZLEI-ONBOARD-01#w1
  - `documents`: KANZLEI-ONBOARD-01#4.2, right paragraph, found by KANZLEI-ONBOARD-01#w1
  - `averaged`: KANZLEI-ONBOARD-01#4.2, right paragraph, found by KANZLEI-ONBOARD-01#w1
- q045 "Übernehmen Sie auch meinen Streit mit dem Vermieter?", expected KANZLEI-ANNAHME-01#1.5
  - today: EStG-4#abs5
  - `replace`: E-Rechnung-2024#rz17, wrong document, found by E-Rechnung-2024#w19
  - `documents`: E-Rechnung-2024#rz17, wrong document, found by E-Rechnung-2024#w19
  - `averaged`: E-Rechnung-2024#rz17, wrong document, found by E-Rechnung-2024#w19
- q059 "Bis zu welchem Betrag kann ich einen Laptop sofort abschreiben?", expected EStG-6#abs2
  - today: EStG-7#abs2a
  - `replace`: EStG-7#abs2, wrong document, found by EStG-7#w5
  - `documents`: EStG-7#abs2a, wrong document, found by EStG-7#w6
  - `averaged`: EStG-7#abs2, wrong document, found by EStG-7#w5
- q068 "Ein Interessent ohne Mandat fragt am Telefon, ob er sein neues Auto von der Steuer absetzen kann. Was dürfen wir ihm sagen?", expected KANZLEI-ANNAHME-01#1.2
  - today: UStG-18#abs10
  - `replace`: KANZLEI-ANNAHME-01#1.2, right paragraph, found by KANZLEI-ANNAHME-01#w1
  - `documents`: KANZLEI-ANNAHME-01#1.2, right paragraph, found by KANZLEI-ANNAHME-01#w1
  - `averaged`: KANZLEI-ANNAHME-01#1.2, right paragraph, found by KANZLEI-ANNAHME-01#w1
- q075 "Ich will nächstes Jahr eine neue Maschine für meinen Betrieb kaufen. Kann ich die Kosten schon dieses Jahr steuerlich berücksichtigen?", expected EStG-7g#abs1
  - today: EStG-6#abs1
  - `replace`: EStG-6#abs1, wrong document, found by EStG-6#w2
  - `documents`: EStG-6#abs1, wrong document, found by EStG-6#w2
  - `averaged`: EStG-6#abs1, wrong document, found by EStG-6#w2
- q077 "Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten?", expected UStG-14a#abs1
  - today: E-Rechnung-2024#rz26
  - `replace`: E-Rechnung-2024#rz27, wrong document, found by E-Rechnung-2024#w30
  - `documents`: E-Rechnung-2024#rz26, wrong document, found by E-Rechnung-2024#w29
  - `averaged`: UStG-14#abs4, wrong document, found by UStG-14#w8
- q090 "Welche umsatzsteuerliche Folge hat ein Formatfehler in einer E-Rechnung?", expected E-Rechnung-2024#rz6a
  - today: E-Rechnung-2026#rz22
  - `replace`: E-Rechnung-2026#rz22, wrong document, found by E-Rechnung-2026#w19
  - `documents`: E-Rechnung-2026#rz22, wrong document, found by E-Rechnung-2026#w19
  - `averaged`: E-Rechnung-2026#rz22, wrong document, found by E-Rechnung-2026#w19
