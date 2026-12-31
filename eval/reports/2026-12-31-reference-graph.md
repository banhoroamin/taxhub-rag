# Following references from the best passages: 2026-12-31

The first 12 passages of today's ranking (`header-header-averaged-cited`), then up to 3 that its first 3 refer to (`forward`), that refer to them (`backward`), or `both`; places left over go to the next of the ranking. `wider` reads 15 without a graph, `today` 12. 98 golden questions with 141 expected paragraphs, 12 linked questions, whose answer spans a reference, with 24. Produced by `make eval-graph`.

| | Golden paragraphs found (of 141) | Linked paragraphs found (of 24) | Passages added for a link, golden / linked | Characters |
|---|---:|---:|---:|---:|
| `today` | 127 | 20 | 0 / 0 | 15,624 |
| `wider` | 131 | 21 | 0 / 0 | 18,632 |
| `forward` | 128 | 21 | 137 / 20 | 19,087 |
| `backward` | 132 | 21 | 160 / 32 | 18,641 |
| `both` | 131 | 22 | 204 / 34 | 18,796 |

## The rule, applied

- `forward` loses ordinary questions: +0 paragraphs of linked questions (3 needed), -3 golden ones (0 needed).
- `backward` is not worth building: +0 paragraphs of linked questions (3 needed), +1 golden ones (0 needed).
- `both` is not worth building: +1 paragraphs of linked questions (3 needed), +0 golden ones (0 needed).

**Chosen: none, retrieval stays as it is.**

## `forward` against `wider`

- Gained (0): none
- Lost (3): q012 HGB-257#abs4, q027 UStG-13b#abs5, q089 E-Rechnung-2024#rz4

## `backward` against `wider`

- Gained (2): q058 E-Rechnung-2024#rz63, l06 EStG-6#abs4
- Lost (1): l05 EStG-7#abs1

## `both` against `wider`

- Gained (2): q058 E-Rechnung-2024#rz63, l06 EStG-6#abs4
- Lost (1): q012 HGB-257#abs4

## Added passages

- q025 "Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer?"
  - E-Rechnung-2024#rz54: UStG-15#abs1 is cited by it (“§ 15 Absatz 1 Satz 2 UStG”)
  - UStG-14a#abs7: UStG-19#abs1 cites it (“§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2”)
  - UStG-14a#abs3: UStG-19#abs1 cites it (“§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2”)
- q027 "Unser Unternehmen kauft 200 Smartphones für 40.000 Euro bei einem Großhändler. Muss der Verkäufer Umsatzsteuer berechnen?"
  - GoBD#rz15: UStG-19#abs1 is cited by it (“§ 19 Absatz 1 Satz 1 UStG”)
  - UStG-14a#abs7: UStG-19#abs1 cites it (“§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2”)
  - **UStG-13b#abs5**: UStG-19#abs1 is cited by it (“§ 19 Absatz 1 oder 4”)
- q028 "Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen?"
  - UStG-14a#abs1: UStG-19#abs1 cites it (“§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2”)
  - UStG-14a#abs7: UStG-19#abs1 cites it (“§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2”)
  - UStG-15#abs1: UStG-13b#abs2 is cited by it (“§ 13b Absatz 1 und 2”)
- q058 "Ab wann muss ich E-Rechnungen ausstellen können?"
  - E-Rechnung-2024#rz3: E-Rechnung-2024#rz62 is cited by it (“Rn. 62 bis 65”)
  - **E-Rechnung-2024#rz63**: E-Rechnung-2024#rz20 is cited by it (“Rn. 20”)
  - UStG-14#abs2: E-Rechnung-2024#rz62 cites it (“§ 14 Absatz 1 und 2 UStG”)
- l01 "Kann das Finanzamt einen Verspätungszuschlag vollautomatisch festsetzen, ohne dass ein Sachbearbeiter meinen Fall ansieht? Und wann ist das so?"
  - AO-152#abs13: AO-152#abs4 is cited by it (“Absätze 2, 4 Satz 2”)
- l02 "Ich gebe meine monatliche Umsatzsteuer-Voranmeldung zu spät ab. Kostet mich das auch 0,25 Prozent der Steuer pro Monat?"
  - UStG-18#abs5a: UStG-18#abs4 is cited by it (“Absätzen 1 bis 4”)
  - UStG-18#abs4a: UStG-18#abs4 is cited by it (“Absätze 3 und 4”)
  - AO-152#abs13: AO-152#abs5 cites it (“Absätze 8 und 13 Satz 2”)
- l03 "Mein Betrieb schafft im Dezember 2026 ein neues Elektroauto an. Wird die Abschreibung im ersten Jahr gekürzt, weil nur noch ein Monat übrig ist?"
  - EStG-4#abs5: EStG-6#abs1 is cited by it (“§ 6 Absatz 1 Nummer 4 Satz 2”)
  - EStG-6#abs2: EStG-6#abs1 is cited by it (“Absatz 1 Nummer 5 bis 6”)
  - EStG-6#abs2a: EStG-6#abs1 is cited by it (“Absatz 1 Nummer 5 bis 6”)
- l04 "Ich möchte meine Papierbelege mit dem Handy abfotografieren. Was muss ich dafür schriftlich regeln, und wie genau muss das Foto dem Original entsprechen?"
  - AO-147#abs2: GoBD#rz130 cites it (“§ 147 Absatz 2 AO”)
  - GoBD#rz157: GoBD#rz130 is cited by it (“Rz. 130”)
  - E-Rechnung-2024#rz61: GoBD#rz130 is cited by it (“Rn. 130 ff.”)
- l05 "Ich habe bisher privat ein Bürogebäude vermietet, Bauantrag 2004. Jetzt lege ich es in meinen Betrieb ein. Wie viel Prozent schreibe ich im Jahr ab, und von welchem Wert?"
  - **EStG-7#abs1**: EStG-7#abs4 cites it (“Absatz 1”)
  - EStG-7#abs5b: EStG-7#abs5 is cited by it (“Absätze 4 bis 5a”)
  - EStG-6#abs6: EStG-6#abs1 is cited by it (“Absatzes 1 Nummer 5 Satz 1 Buchstabe a”)
- l06 "Ein anderer Unternehmer hat mir eine Maschine für meinen Betrieb geschenkt. Ich mache nur eine Einnahmen-Überschussrechnung. Von welchem Wert darf ich abschreiben?"
  - **EStG-6#abs4**: EStG-4#abs1 is cited by it (“§ 4 Absatz 1 Satz 8”)
  - EStG-6#abs1: EStG-4#abs5 cites it (“§ 6 Absatz 1 Nummer 4 Satz 2”)
  - EStG-6#abs5: EStG-4#abs1 is cited by it (“§ 4 Absatz 1 Satz 4”)
- l07 "Ich habe für eine Maschine einen Investitionsabzugsbetrag genutzt und sie dann zu früh verkauft. Das Finanzamt macht alles rückgängig. Laufen die Nachzahlungszinsen erst 15 Monate nach dem Jahr des Verkaufs los?"
  - AO-149#abs4: AO-233a#abs2 is cited by it (“§ 233a Absatz 2 Satz 1 und 2”)
  - EStG-7g#abs7: EStG-7g#abs1 is cited by it (“Absätze 1 bis 6”)
  - AO-233a#abs6: AO-233a#abs2a is cited by it (“Absätze 1 bis 5”)
- l08 "Ich bin Fliesenleger und arbeite für einen Bauunternehmer, der selbst Bauleistungen erbringt. Wer schuldet die Umsatzsteuer, und welcher Hinweis gehört auf meine Rechnung?"
  - UStG-19#abs1: UStG-13b#abs5 cites it (“§ 19 Absatz 1 oder 4”)
  - UStG-13b#abs1: UStG-13b#abs5 cites it (“Absätzen 1 und 2 Nummer 1 bis 3”)
  - UStG-14#abs2: UStG-14a#abs1 cites it (“§ 14 Absatz 2 Satz 5”)
- l09 "Ich bin Kleinunternehmer und liefere Ware an eine Firma in Italien. Müssen die Umsatzsteuer-Identifikationsnummern von uns beiden auf die Rechnung?"
  - UStG-18#abs3: UStG-19#abs1 cites it (“§ 18 Absatz 1 bis 4”)
  - UStG-13b#abs5: UStG-19#abs1 is cited by it (“§ 19 Absatz 1 oder 4”)
  - UStG-18#abs4a: UStG-19#abs1 cites it (“§ 18 Absatz 4a”)
- l10 "Ein Lieferant schickt mir seine Rechnungen als XML-Datei. Woran erkenne ich, ob das eine echte elektronische Rechnung ist, und genügt es, nur diese Datei zu speichern?"
  - E-Rechnung-2024#rz24: E-Rechnung-2024#rz31 is cited by it (“Rn. 28 bis 32”)
  - E-Rechnung-2024#rz12: E-Rechnung-2024#rz31 is cited by it (“Rn. 24 bis 34”)
  - AO-147#abs2: GoBD#rz125 cites it (“§ 147 Absatz 2 Nummer 2 AO”)
- l11 "Ich lade einen Kunden zum Geschäftsessen ein. Welchen Teil der Kosten darf ich als Betriebsausgabe abziehen, und bekomme ich trotzdem die ganze Vorsteuer?"
  - E-Rechnung-2024#rz54: UStG-15#abs1 is cited by it (“§ 15 Absatz 1 Satz 2 UStG”)
  - E-Rechnung-2024#rz56: UStG-15#abs1 is cited by it (“§ 15 Absatz 1 Satz 1 Nummer 1 UStG”)
  - UStG-13b#abs2: UStG-15#abs1 cites it (“§ 13b Absatz 1 und 2”)
- l12 "Darf ich einem Geschäftskunden eine einfache PDF-Rechnung mailen, ohne ihn vorher zu fragen?"
  - E-Rechnung-2024#rz31: E-Rechnung-2024#rz6 cites it (“Rn. 30 bis 32”)
  - E-Rechnung-2024#rz14: E-Rechnung-2024#rz40 is cited by it (“Rn. 40 und 62”)
  - E-Rechnung-2024#rz62: E-Rechnung-2024#rz40 is cited by it (“Rn. 40”)

## The graph

- 466 links between passages: 337 within a document, 129 between two.
- 48 references to a whole paragraph of several passages, not followed.
- 319 to 134 documents or sections that are not in the corpus. Most often, with the number of passages: § 146 AO (27), § 4 UStG (12), § 239 HGB (12), § 145 AO (11), § 16 UStG (11), § 1 UStG (10), § 27 UStG (8), § 238 HGB (8), § 22 UStG (7), § 3a UStG (7), § 14c UStG (5), § 10 UStG (5), § 3 UStG (4), § 24 UStG (4), § 25 UStG (4).
- Not followed for another reason: 60 unknown law, 49 foreign, 4 no law.
- Following it takes 0.0 ms per question, 95th percentile 0.1 ms.

## Reading

Following references is not kept. No candidate finds 3 more of the linked paragraphs than simply
reading 3 more passages; `both`, the best, finds 1 more.

- **The search already finds both ends.** For 9 of the 12 linked questions, both paragraphs are among
  the first 12 without a graph. A question that needs two paragraphs usually speaks of both, and
  hybrid retrieval and reranker find each by its own words.
- **There was little left to gain.** `wider` finds 21 of 24, so only a perfect candidate could reach the
  3 more the rule asks for. That was not known when the rule was written. It makes this result weaker
  than it looks: the questions show that the graph is rarely needed here, not that it could never help.
  The other half of the rule does not depend on it: `forward` also loses ordinary questions.
- **Where the search failed, the graph mostly failed too.** `wider` misses three paragraphs.
  For l06, § 6 Abs. 7 EStG is not even among the 30 reranked passages. It cites the first passage
  found, so `backward` reaches it, but three other linked passages are closer to the question and
  take the places. For l10, GoBD Rz. 119 is linked with a passage in fifth place, and only the first 3
  are followed. Only § 6 Abs. 4 EStG (l06) gets in.
- **Places are not free.** The 137 passages `forward` adds for a link bring none of the expected
  golden paragraphs; its 1 more than today comes from a place left to the ranking. The next 3 of the
  ranking bring 4. The 160 of `backward` bring 3, two of which the ranking had in places 13 to 15
  anyway. The three paragraphs `forward` loses (q012, q027, q089) stood there too and were pushed out
  by linked ones.
- **`backward` is ahead by one golden paragraph, and by luck.** Margin number 63 answers q058, but was
  reached because it mentions Rn. 20 in passing, for the form of a consent. The same for l06: § 6
  Abs. 4 names § 4 Abs. 1 only as an exception ("außer in den Fällen der Einlage"). Both passages are
  right, neither link says why. And backward links multiply as laws are added
  (`2026-12-30-reference-growth.md`).

The links themselves are sound: 60 drawn at random were all right, and 30 passages read in full had
no missed link, only one reference to a chapter ("unter 5.4"), a form the reader does not cover. The final
review found one more: a letter that names another letter once and then only gives its numbers
(E-Rechnung-2026 Rn. 22, "Rn. 6b", "Rn. 35a") is read as citing itself. It costs two links here, and
has to be solved before cited passages are looked up (Phase 4). The experiment fails on usefulness,
not on extraction.

What to keep in mind:

- The figures of a trial on the golden set were known when the rule was written: forward +1,
  backward +3, reading 15 passages +4. The linked questions were new.
- 12 questions show a large effect or none. Questions and extractor have the same author; links
  drawn by chance and the owner's review reduce that bias, they do not remove it.
- Following more than 3 passages might reach l10, more places for links l06. Neither was tried after
  seeing the result: that would be fitting the settings to 12 questions.
- Worth measuring again when the corpus has grown: more passages compete for the same places, and
  the forward targets are more often there.
- `wider` finds 4 more golden paragraphs than today's 12 passages, for 3,000 more characters. How many the
  model gets is decided by the generation eval (Phase 3).
