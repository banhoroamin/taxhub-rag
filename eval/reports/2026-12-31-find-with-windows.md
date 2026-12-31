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

## Reading

Searching windows is not kept. All three ways put the right document first once less than today, and none
reaches the 3 more questions the rule asks for.

A window of 720 characters shares 15% of its length with the one before (the *overlap*): the text at
a cut also appears in the next window, so a sentence shorter than the overlap is whole in one of them. A
window *stands for* a section if at least half of the section lies in it, or if the section fills at least half of the window. That is how a window leads back to something that can be cited.

**What windows do at each stage**

Windows differ from sections in length and in what stands in front of them (see "What to keep in mind"), so
no difference between the two is put down to length here.

- **BM25: hardly anything.** With windows of 400, 720, 1,000, 1,400 and 2,000 characters the right document
  comes first for 72, 71, 71, 72 and 72 questions; with sections for 72. The lead windows had in the
  [chunking comparison](2026-12-05-chunking-comparison.md) (0.811 against 0.743, 74 questions, 18 documents)
  is gone. That comparison did not filter by visibility. On the 75 questions up to q086 and today's 30
  documents, windows of 720 lead 54 to 52 without the filter, and are level with it, 55 to 55.
- **Dense retrieval: a little better with windows**, 69 and 71 against 67. This was the hope behind the
  experiment. It does not last: fused with BM25, windows of 720 are 2 questions behind sections, and those of
  2,000 level. Whether chance explains the lead was not tested.
- **Reranked:** 87 with windows of 720, 90 with windows of 2,000, 88 with sections.

**Why the three ways fail**

- **`replace` finds the document and misses the paragraph.** It loses 13 right paragraphs. For 10 of them the
  first section is still in a right document, but is another paragraph. In 5 of these 10, the first window even
  holds a part of the expected paragraph, but stands for its neighbour (q007, q011, q015, q083, q087). In 9
  of the 10 the expected paragraph is still among the first 4.
- **`documents` changes little at the top and loses below.** One more right paragraph first, one document
  less, and 3 fewer expected paragraphs among the first 6 and among the first 12.
- **`averaged` finds more and orders worse.** 3 more expected paragraphs among the first 6 and among the first
  12, with fewer characters, but 2 fewer right paragraphs first. For q095 both rankings have the right document
  first, and their average does not: it adds up scores of sections, not of documents.
- **The documents gained are the same two in all three ways**, q039 and q068. In both, the first window joins
  two neighbouring sections of the firm's handbook. All three also lose q066 and q081, where the first
  window belongs to a wrong document.

**Chance.** For the document, 2 gained and 3 lost says nothing (p = 1.00). Of the first places, the only
difference chance does not easily explain is a loss: the paragraphs of `replace`, 4 gained and 13 lost (p = 0.05).

**Windows of 2,000 characters** put the right document first for 90 questions after the reranker, the
highest count in the table of stages. They are not kept:

- 5 gained (q006, q025, q039, q068, q075) and 3 lost (q065, q081, q088): p = 0.73. The gain of 2 is under the 3
  the rule asks for.
- They were no candidate, by a decision made before the measurement. Making them one now would be choosing
  the size by its result.
- Only documents were measured. One such window stands for 2.8 sections on average (1.3 at 720), so which
  paragraph to cite stays open.

That larger windows find documents better is a hypothesis to test on a larger corpus with new questions, not a
finding.

**What was known beforehand.** The BM25 figures of a trial were known when the rule was written, and a negative
result was expected. One row of that trial misled: 70, 69, 68 and 64 questions for windows of 400, 1,000,
1,400 and 2,000 characters looked like an effect of length. The trial hid from clients every
window that touched an internal section, and with it the public sections next to it. At 2,000 it has 8 right
documents fewer than the windows measured here, and 7 of the 8 are questions about handbook documents with
public and internal sections. With such windows left visible, the trial finds 70. The windows measured here
are cut where visibility changes, which gives the 72 above. So the fall at 2,000 came mostly from hiding public text, not from length.

Nothing internal reached a client: 29,250 hits for client questions were checked, over all three ways, and
none was internal or found by an internal window.

What to keep in mind:

- 98 questions, 10 of them with a wrong document today. Only a large effect shows.
- Length is not the only thing that changes. A section is embedded and reranked with its own citation in
  front ("§ 19 Abs. 3 UStG"), a window only with its document's ("§ 19 UStG"); the title is the same. BM25
  counts the words of the citation too, twice, so the same holds there. Only windows of different sizes
  compare length with the same header.
- One size was a candidate. Another could do better; choosing it on these questions would not show it.
- `averaged` is worth another look when the generation eval (Phase 3) decides how many passages the model
  gets: 123 of 141 expected paragraphs in 6 passages against 120, in 7,282 characters against 8,657. The
  rule was about first places, and there it loses.
- Windows cost 752 more vectors and 13,312 more reranker scores for this measurement. They are removed again;
  `MEASURED` in `rag/eval/run_windows.py` says how to get them back.
