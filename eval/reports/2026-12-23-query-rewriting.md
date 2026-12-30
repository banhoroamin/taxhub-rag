# Rewriting the question before the search: 2026-12-23

`ministral-3:8b` rewrites the question in three ways; the question itself is always searched too and counts for half. `legal`: in the words of the law. `hyde`: a made-up paragraph that would answer it, compared by meaning only. `multi`: asked in three other ways. The best 30 passages together go to the reranker, which reads the original question. 98 golden questions with 141 expected paragraphs; 168 generated questions that ask for a paragraph by its number and 59 with the section named are not rewritten. Counts are questions with the right one first, unless the column says otherwise. Produced by `make eval-rewrite`.

| | Document (of 98) | Paragraph (of 98) | Paragraph MRR | Expected paragraphs in first 6 (of 141) | in first 12 | `exact_ref` (of 4) | Probe document (of 168) | Probe paragraph (of 168) | Section named, paragraph (of 59) | Characters in 6 | in 12 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `header-header-averaged-cited` | 88 | 74 | 0.836 | 120 | 127 | 4 | 162 | 160 | 55 | 8,657 | 15,624 |
| `legal` | 88 | 73 | 0.832 | 119 | 127 | 4 | 162 | 160 | 55 | 9,132 | 17,025 |
| `hyde` | 87 | 73 | 0.835 | 122 | 131 | 4 | 162 | 160 | 55 | 8,273 | 14,843 |
| `multi` | 87 | 73 | 0.834 | 121 | 131 | 4 | 162 | 160 | 55 | 9,010 | 16,254 |

## The rule, applied

- `legal` makes something worse: paragraphs first 73 instead of 74, MRR 0.832 instead of 0.836, among the first 6 119 instead of 120; -1 paragraphs first (3 needed), +0 among the first 12 (or 5).
- `hyde` makes something worse: paragraphs first 73 instead of 74, MRR 0.835 instead of 0.836; -1 paragraphs first (3 needed), +4 among the first 12 (or 5).
- `multi` makes something worse: paragraphs first 73 instead of 74, MRR 0.834 instead of 0.836; -1 paragraphs first (3 needed), +4 among the first 12 (or 5).

**Chosen: none, questions are not rewritten.**

## `legal` against today's ranking

- Document gained (4): q025, q039, q059, q077
- Document lost (4): q046, q089, q095, q105
- Paragraph gained (5): q005, q025, q039, q053, q077
- Paragraph lost (6): q012, q071, q083, q088, q095, q105
- Sign test for the paragraph: p = 1.00

## `hyde` against today's ranking

- Document gained (1): q039
- Document lost (2): q046, q066
- Paragraph gained (2): q039, q053
- Paragraph lost (3): q066, q071, q083
- Sign test for the paragraph: p = 1.00

## `multi` against today's ranking

- Document gained (2): q025, q039
- Document lost (3): q089, q095, q105
- Paragraph gained (3): q025, q039, q046
- Paragraph lost (4): q007, q071, q095, q105
- Sign test for the paragraph: p = 1.00

## The model's answers

106 questions, NVIDIA GeForce RTX 4070 Laptop GPU, one at a time. An unusable answer leaves the question's own search as it is. Paragraph numbers the model added are taken out before words are searched.

| | Unusable | With paragraph numbers | Median | 95th percentile |
|---|---:|---:|---:|---:|
| `legal` | 0 | 27 | 1,401 ms | 2,436 ms |
| `hyde` | 1 | 34 | 3,668 ms | 4,843 ms |
| `multi` | 0 | 0 | 2,272 ms | 3,105 ms |

What was searched for some questions:

- q001 "Ich habe letztes Jahr 20.000 Euro Umsatz gemacht. Muss ich auf meine Umsätze Umsatzsteuer zahlen?"
  - `legal`: Erfüllt der steuerpflichtige Unternehmer im abgelaufenen Wirtschaftsjahr einen Umsatz von 20.000 Euro, unterliegt dieser der gesetzlichen Umsatzsteuerpflicht?
  - `hyde`: Die Umsatzsteuerpflicht entsteht bei der Lieferung von Gegenständen oder der Erbringung von Dienstleistungen durch einen Unternehmer im Rahmen seines Unternehmens. Als Unternehmer gilt, wer eine gewerbliche oder berufliche Tätigkeit selbstständig ausübt, auch wenn der Umsatz unter der Kleinunternehmergrenze liegt. Die Umsatzsteuer ist auf die entgeltlichen Umsätze zu erheben, soweit diese nicht von einer Steuerbefreiung erfasst werden.
  - `multi`: Ich habe im vergangenen Jahr insgesamt 20.000 Euro mit meinem Geschäft verdient. Bin ich verpflichtet, auf diese Einnahmen Umsatzsteuer abzuführen? / Wie ist die steuerliche Behandlung von Umsätzen in Höhe von 20.000 Euro im vergangenen Jahr zu bewerten, insbesondere in Bezug auf die Umsatzsteuerpflicht? / Umsatz 20.000 Euro – Umsatzsteuerpflicht?

- q025 "Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer?"
  - `legal`: Welcher Leistungsempfänger ist für die Abführung der Umsatzsteuer bei einer von einem Unternehmer aus einem Drittland erbrachten elektronischen Dienstleistung verantwortlich, wenn keine Steuer ausgewiesen wird?
  - `hyde`: Die Lieferung von digitalen Dienstleistungen, insbesondere von Software-Abos, an Unternehmer für deren unternehmerische Zwecke unterliegt der Umsatzsteuer. Bei Dienstleistungen durch einen Unternehmer aus einem anderen Mitgliedstaat der Europäischen Union wird die Steuer nach dem Ort der Leistungspflicht, also dem Ort des Leistenden, erhoben, sofern der Leistende keine Steuerbefreiung nach § 4 Nr. 1a UStG in Anspruch nimmt. Fehlt eine korrekte Ausweisung der Steuer im Rechnungsbetrag, obliegt dem Leistungsempfänger die Nachweispflicht über die steuerliche Behandlung im Rahmen der Umsatzsteuer-Voranmeldung.
  - `multi`: Wie funktioniert das mit der Steuer auf mein Software-Abo aus Irland, wenn ich selbstständig bin und keine MwSt. auf der Rechnung steht? / Als selbstständiger Unternehmer habe ich eine Rechnung von einem irischen Anbieter für ein Software-Abo erhalten, die keine Umsatzsteuer ausweist. Wer ist hier eigentlich für die korrekte Abführung der Steuer zuständig? / Software-Abo, irischer Anbieter, keine MwSt. auf Rechnung, Selbstständiger – wer trägt die Steuerlast?

- q027 "Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen?"
  - `legal`: Erfolgt der Erwerb von 200 Mobilfunkgeräten im Rahmen einer Lieferung durch einen Großhändler an ein Unternehmen gegen Entgelt von 40.000 Euro, unterliegt dieser Vorgang der Besteuerung nach dem Umsatzsteuergesetz?
  - `hyde`: Die Lieferung von Gegenständen im Sinne des § 3 Abs. 1 des Umsatzsteuergesetzes unterliegt der Umsatzsteuer, sofern der Liefernde als Unternehmer im Sinne des § 2 Abs. 1 UStG handelt und die Leistung im Rahmen seines Unternehmens erfolgt. Bei der Lieferung von beweglichen körperlichen Gegenständen, wie etwa Smartphones, ist der Lieferant verpflichtet, die gesetzliche Umsatzsteuer auf den Entgeltbetrag zu erheben, sofern keine Steuerbefreiung nach den §§ 4 bis 13 UStG vorliegt. Das Entgelt umfasst alle Gegenleistungen, die der Leistungsempfänger für die Lieferung aufwendet, einschließlich der Zahlungsbedingungen und sonstiger Vorteile.
  - `multi`: Wenn wir als Firma gerade 200 Handys für insgesamt 40.000 Euro gekauft haben, muss der Händler dann noch die Mehrwertsteuer draufpacken? / Inwiefern ist der Großhändler bei einem Liefergeschäft über 200 Mobiltelefone im Wert von 40.000 Euro zur Ausweisung der Umsatzsteuer verpflichtet? / Umsatzsteuerpflicht Großhandel Mobiltelefone 200 Stück 40.000 Euro

- q050 "Stimmt es, dass die Kleinunternehmergrenze bei 22.000 Euro liegt?"
  - `legal`: Beträgt die Umsatzgrenze für die Anwendung der Regelungen des des Umsatzsteuergesetzes für die Kleinunternehmerregelung 22.000 Euro im Kalenderjahr?
  - `hyde`: Die Kleinunternehmerregelung nach § 19 des Umsatzsteuergesetzes findet Anwendung, wenn der Gesamtumsatz im vorangegangenen Kalenderjahr 22.000 Euro nicht überschreitet und voraussichtlich auch im laufenden Jahr nicht überschritten wird. Der Gesamtumsatz umfasst alle steuerpflichtigen und steuerfreien Umsätze, soweit sie nicht von der Regelung ausgenommen sind. Bei Überschreiten dieser Grenze entfällt die Befreiung von der Umsatzsteuerpflicht für das folgende Kalenderjahr.
  - `multi`: Kann ich als Selbstständiger mit einem Umsatz von 22.000 Euro im Jahr noch als Kleinunternehmer gelten? / Wird ein Freiberufler oder Gewerbetreibender, dessen Jahresumsatz bei etwa 22.000 Euro liegt, automatisch als Kleinunternehmer nach deutschem Steuerrecht behandelt? / Kleinunternehmerregelung – Umsatzgrenze 22.000 Euro – zutreffend?

- q058 "Ab wann muss ich E-Rechnungen ausstellen können?"
  - `legal`: Ab welchem Zeitpunkt sind elektronische Rechnungen gemäß den gesetzlichen Vorgaben zu erstellen und auszustellen?
  - `hyde`: Ab dem 1. Januar 2025 ist der Empfänger von Leistungen verpflichtet, von seinem Leistungsgeber eine elektronische Rechnung zu verlangen, sofern dieser die technische Möglichkeit hierzu bietet. Eine Rechnung gilt als elektronisch erstellt, wenn sie in einem strukturierten elektronischen Format ausgestellt und übermittelt wird, das eine automatisierte Verarbeitung ermöglicht. Ausnahmen gelten für bestimmte Branchen oder Leistungsempfänger, die nachweislich keine technische Infrastruktur für die elektronische Rechnungsstellung besitzen. Die Pflicht zur elektronischen Rechnungsstellung erstreckt sich auf alle steuerpflichtigen Lieferungen und Leistungen, soweit nicht abweichende Regelungen für Kleinunternehmer oder bestimmte Ausnahmen gelten.
  - `multi`: Wann bin ich verpflichtet, meine Rechnungen nur noch digital auszustellen? / Ab welchem Zeitpunkt sind elektronische Rechnungen gegenüber meinen Kunden zwingend vorzulegen? / E-Rechnungspflicht – ab wann?

- q059 "Bis zu welchem Betrag kann ich einen Laptop sofort abschreiben?"
  - `legal`: Bis zu welchem Betrag können selbst erworbene Wirtschaftsgüter des Anlagevermögens im Jahr der Anschaffung oder Herstellung voll abgesetzt werden?
  - `hyde`: Die sofortige vollumfängliche Abschreibung von Wirtschaftsgütern des Anlagevermögens ist für abnutzbare bewegliche Wirtschaftsgüter des Umlaufvermögens oder bestimmte geringwertige Wirtschaftsgüter des Anlagevermögens unter den Voraussetzungen des § 6 Abs. 2 EStG möglich. Hierzu zählen insbesondere abnutzbare bewegliche Wirtschaftsgüter des Anlagevermögens mit einer Anschaffungs- oder Herstellungskosten von bis zu 1.000 Euro netto, die im selben Wirtschaftsjahr angeschafft oder hergestellt und selbst genutzt werden. Die Abschreibung erfolgt in voller Höhe im Jahr der Anschaffung oder Herstellung.
  - `multi`: Wie hoch darf der Wert eines Laptops sein, damit ich ihn im Jahr der Anschaffung komplett als Betriebsausgabe oder Werbungskosten absetzen kann? / Welche Wertgrenze gilt für die sofortige Abschreibung eines Laptops im Rahmen der steuerlichen Abzugsfähigkeit? / Abschreibungsgrenze Laptop sofort

## Reading

**Questions are not rewritten.** With the reranker in place, all three techniques put the right
paragraph first for 73 questions instead of 74, and none brings either of the two gains the rule
asks for.

- **They do bring in passages that were missing.** Among the 30 that reach the reranker there are 138
  of the 141 expected paragraphs with `multi`, 134 with `hyde` and 133 with `legal`, against 132
  today. The two questions with nothing right in their 30 (q045, q058) get something with `hyde`, one
  of them with `multi`.
- **Without the reranker, `multi` would have looked good:** 67 paragraphs first instead of 63 and 129
  expected paragraphs among the first 12 instead of 121, on the same hybrid. The reranker alone
  already gives 74 and 127, and repairs most of what `multi` repairs.
- **What is gained is lost elsewhere.** `legal` gains 5 questions and loses 6, `hyde` 2 and 3, `multi`
  3 and 4. The losses are near misses: the right paragraph falls from place 1 to 2, 3 or 4, behind a
  neighbour on the same topic (§ 147 AO Abs. 4 before § 257 HGB Abs. 5 in q012). Half of the final
  score is the fused one, and a rewrite moves it towards the general topic.
- **`hyde` and `multi` are close to the second way to pass:** 4 more expected paragraphs among the
  first 12, where 5 were needed. They would still have failed, because they put fewer right paragraphs
  first and lower the MRR. The rule was written before the measurement and is not adjusted after it.
- **The small model makes the mistakes one would fear.** 24 of the 318 rewrites were
  read before any score was known. Among the mistakes: the outdated limit of 22,000 euros, from the
  model's memory, in two rewrites of a question that says 105,000 (in 4 of all 318); a question about
  an unsigned mandate that became one about a missing tax return; invented deadlines in a paragraph
  of `hyde`. All prompts forbid paragraph numbers, and those of `legal` and `multi` new amounts; 27
  `legal` answers contain paragraph numbers all the same. The code removes these numbers (of a list
  like "§§ 14 und 14a" only the first), not wrong amounts.
- **It is slow:** 1.4 to 3.7 seconds before the search starts, against a third of a second for the
  reranker.
- **Smartphones (q027) is still not solved:** § 13b Abs. 2 moves from third to second with all three.
  The Irish software subscription (q025) is solved by `legal` and `multi`.
- **References and visibility** are untouched: questions that name a paragraph are not rewritten, and no
  client question finds an internal passage.

What this does not say:

- One question more or less is noise (p = 1.00 for all three). The measurement shows no gain; it does
  not show harm.
- 98 questions, one corpus, one small model of 8 billion parameters, chosen on 12 invented questions.
  A larger model might make fewer of these mistakes.
- The original question's weight of one half was set in advance and not tuned. Nor was it tried to add
  the new passages to the 30 without touching the fused score, which is where `multi` helps.
- The numbers for the 30 and for the ranking without the reranker were computed once, next to the
  committed script. The vectors and scores of the rewrites are only in the commit that added them.
