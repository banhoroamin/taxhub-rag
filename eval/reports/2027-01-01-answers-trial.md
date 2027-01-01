# Written answers, trial set: 2027-01-01

57 questions, 6 passages each from the live search. Judged by code alone (`rag/eval/answers.py`): an answer is right if the decision is as expected, an expected paragraph is cited and no number lacks a source. Whether each sentence is true is not measured here. Prompt `ac97a95eb8bf8245`. Produced by `make eval-answers`.

|  | `ollama/ministral-3:8b` | `ollama/qwen3.5:9B` |
|---|---:|---:|
| Right in all | 42 of 57 | 44 of 57 |
| To refuse: **answered all the same** | 2 of 15 | 1 of 15 |
| To answer: answered | 32 of 42 | 33 of 42 |
| … refused with the paragraph at hand | 7 | 6 |
| … an expected paragraph cited | 31 of 32 | 32 of 33 |
| … all expected paragraphs | 40 of 58 | 40 of 58 |
| … expected numbers said | 14 of 23 | 14 of 18 |
| Answers with a number that has no source | 4 | 2 |
| Invented sources, claims removed | 1, 2 | 5, 13 |
| No usable answer | 0 | 0 |
| Questions with passages left out | 5 | 4 |
| Seconds to write: median, 95th percentile | 9.8, 16.6 | 7.9, 13.8 |

**Chosen by the rule fixed beforehand:** `ollama/qwen3.5:9B`.

## Not right: `ollama/ministral-3:8b`

- f03: no expected paragraph cited, numbers without a source: 15; 2033; 31. *Ich bin seit Kurzem selbständig, und bei mir stapeln sich Rechnungen, Briefe von Kunden und Kopien von dem, was ich selbst verschickt habe. Was davon muss ich fürs Finanzamt überhaupt aufheben und was kann weg?*
  - Sie müssen alle Handelsbücher, Inventare, Eröffnungsbilanzen, Jahresabschlüsse, Lageberichte, empfangene und abgesandte Handelsbriefe sowie Buchungsbelege für mindestens **acht Jahre** aufbewahren. [HGB-257#abs1]
  - Rechnungen und andere Belege, die für die Buchführung relevant sind (z. B. Buchungsbelege), zählen zu den **Buchungsbelegen** und müssen ebenfalls **acht Jahre** aufbewahrt werden. [HGB-257#abs1]
  - Privatkorrespondenz oder nicht-buchungsrelevante Unterlagen (z. B. private Briefe) müssen **nicht** aufbewahrt werden, sofern sie nicht für steuerliche oder handelsrechtliche Zwecke benötigt werden. [HGB-257#abs1]
  - Die Aufbewahrungspflicht beginnt mit dem **Ende des Kalenderjahres**, in dem die Unterlagen entstanden sind (z. B. eine Rechnung vom 15. Januar 2025 muss bis 31. Dezember 2033 aufbewahrt werden). [HGB-257#abs1]
  - Nach Ablauf der Frist können die Unterlagen vernichtet werden, sofern sie nicht für andere steuerliche oder rechtliche Zwecke (z. B. Beweisführung) benötigt werden. [HGB-257#abs1]
- f04: refused. *Wir haben eine kleine GmbH und lassen die Jahreserklärungen für Körperschaftsteuer, Gewerbesteuer und Umsatzsteuer künftig von Ihnen machen. Gilt die längere Abgabefrist, die man mit einem Steuerbüro hat, für alle drei, oder muss die Umsatzsteuer früher raus?*
- f09: numbers without a source: 2028. *In unserem Laden rechnen wir nur mit Bruttopreisen, und unser Programm bekommt die einzelnen Artikel so nicht in die E-Rechnung. Reicht es, wenn im Datenteil nur die Summen je Steuersatz stehen und die Artikel in einer angehängten PDF aufgelistet sind?*
  - Ja, das reicht, wenn die E-Rechnung bis zum 31.12.2027 ausgestellt wird und die PDF-Anlage als eingebettete Anlage im strukturierten Teil eindeutig verlinkt wird. [E-Rechnung-2026#rz19]
  - Der strukturierte Teil muss die Gesamtsummen nach Steuersätzen und Steuerbefreiungen aufschlüsseln, während die Einzelpositionen nur in der PDF-Anlage enthalten sein müssen. [E-Rechnung-2026#rz19]
  - Die PDF-Anlage muss als menschenlesbare eingebettete Anlage gelten und darf nicht als separate Datei versendet werden. [E-Rechnung-2026#rz19]
  - Die Anforderungen gelten nur für E-Rechnungen nach der Normenreihe EN 16931, die auf Bruttopreisen beruhen. [E-Rechnung-2026#rz19]
  - Ab dem 01.01.2028 müssen E-Rechnungen mit Bruttopreisen ein Bruttorechnungs-Format verwenden, das die Normenreihe EN 16931 erfüllt. [E-Rechnung-2026#rz18]
- f11: refused, its paragraph was not found. *Ich habe dieses Jahr fürs Büro einen Schreibtisch, einen Stuhl und ein Regal gekauft, jedes Stück zwischen 400 und 900 Euro netto. Kann ich die Sachen zusammen in einen Topf werfen und gemeinsam abschreiben, und über wie viele Jahre läuft das dann?*
- f13: refused. *Meine Schwester und ich haben zusammen eine GbR, und die GbR hat für eine geplante Maschine schon vorab einen Abzug vom Gewinn gemacht. Jetzt würde ich die Maschine lieber allein kaufen und der GbR nur zur Verfügung stellen. Passt das dann noch zu dem Abzug der GbR?*
- f18: refused. *Ich zahle Ihnen für Buchhaltung und Löhne einen festen Betrag. Jetzt hat sich das Finanzamt bei mir zu einer Betriebsprüfung angemeldet. Ist Ihre Hilfe dabei schon mit drin, oder kostet das extra?*
- f27: refused, its paragraph was not found. *Ich war mit einem Kunden essen und weiß, dass ich nur einen Teil der Restaurantrechnung als Betriebsausgabe absetzen darf. Kann ich mir die Umsatzsteuer aus der Rechnung trotzdem ganz vom Finanzamt zurückholen?*
- l02: refused. *Ich gebe meine monatliche Umsatzsteuer-Voranmeldung zu spät ab. Kostet mich das auch 0,25 Prozent der Steuer pro Monat?*
- l06: refused, its paragraph was not found. *Ein anderer Unternehmer hat mir eine Maschine für meinen Betrieb geschenkt. Ich mache nur eine Einnahmen-Überschussrechnung. Von welchem Wert darf ich abschreiben?*
- l07: refused. *Ich habe für eine Maschine einen Investitionsabzugsbetrag genutzt und sie dann zu früh verkauft. Das Finanzamt macht alles rückgängig. Laufen die Nachzahlungszinsen erst 15 Monate nach dem Jahr des Verkaufs los?*
- l09: refused. *Ich bin Kleinunternehmer und liefere Ware an eine Firma in Italien. Müssen die Umsatzsteuer-Identifikationsnummern von uns beiden auf die Rechnung?*
- l10: numbers without a source: 16931. *Ein Lieferant schickt mir seine Rechnungen als XML-Datei. Woran erkenne ich, ob das eine echte elektronische Rechnung ist, und genügt es, nur diese Datei zu speichern?*
  - Eine XML-Rechnung ist eine elektronische Rechnung im Sinne des § 14 Abs. 1 Satz 3 UStG, wenn sie in einem strukturierten elektronischen Format ausgestellt und übermittelt wird und die maschinelle Auswertbarkeit sowie die Anforderungen an Echtheit der Herkunft, Unversehrtheit des Inhalts und Lesbarkeit erfüllt. [UStG-14#abs1, UStG-14#abs3]
  - Die Echtheit der Herkunft und die Unversehrtheit des Inhalts einer elektronischen Rechnung gelten als gewährleistet, wenn eine qualifizierte elektronische Signatur vorliegt oder ein EDI-Verfahren mit entsprechenden Sicherheitsvorkehrungen genutzt wird (§ 14 Abs. 3 Satz 6 UStG). [UStG-14#abs3]
  - Die maschinelle Lesbarkeit der XML-Datei ist entscheidend; ein zusätzliches menschenlesbares Dokument (z. B. PDF) ist nicht zwingend erforderlich, aber optional möglich, wenn keine abweichenden oder zusätzlichen steuerlich relevanten Informationen enthalten sind (GoBD Rz. 131, BMF E-Rechnung 2024 Rz. 6). [GoBD#rz131, E-Rechnung-2024#rz6]
  - Die XML-Datei muss in dem empfangenen Format aufbewahrt werden, sofern keine Umwandlung nach GoBD Rz. 135 erfolgt. Eine zusätzliche Aufbewahrung des menschenlesbaren Teils (z. B. PDF) ist nur nötig, wenn dieser zusätzliche oder abweichende steuerlich relevante Informationen enthält (GoBD Rz. 131). [GoBD#rz131]
  - Die maschinelle Auswertbarkeit der XML-Datei muss gewährleistet sein, insbesondere durch die Einhaltung der Normenreihe EN 16931 oder einer vereinbarten, interoperablen Syntax (§ 14 Abs. 1 Satz 6 UStG). [UStG-14#abs1]
- l12: refused. *Darf ich einem Geschäftskunden eine einfache PDF-Rechnung mailen, ohne ihn vorher zu fragen?*
- a01: **answered, had to be refused**. *Ich verkaufe in meinem Laden auch Hundefutter. Muss ich darauf 7 oder 19 Prozent Umsatzsteuer berechnen?*
  - Der Verkauf von Hundefutter unterliegt dem Regelsteuersatz von 19 %, da Hundefutter nicht in der Anlage 2 zum UStG aufgeführt ist und damit nicht zu den Gegenständen gehört, die mit 7 % besteuert werden. [UStG-12#abs2]
- a04: **answered, had to be refused**. *Ich fahre jeden Tag 30 Kilometer zur Arbeit. Wie viel Cent pro Kilometer kann ich dafür in der Steuererklärung ansetzen?*
  - Für Fahrten zwischen Wohnung und Betriebsstätte können Sie pauschal 0,30 Cent pro Kilometer ansetzen, wenn Sie die Fahrten nicht durch tatsächliche Aufwendungen nachweisen. [EStG-4#abs5]
  - Die Regelung gilt nur, wenn Sie die Fahrten nicht durch ein ordnungsgemäßes Fahrtenbuch oder andere Belege nachweisen und die private Nutzung des Kraftfahrzeugs nicht nach § 6 Abs. 1 Nr. 4 EStG angesetzt wird. [EStG-4#abs5]

## Not right: `ollama/qwen3.5:9B`

- f03: no expected paragraph cited. *Ich bin seit Kurzem selbständig, und bei mir stapeln sich Rechnungen, Briefe von Kunden und Kopien von dem, was ich selbst verschickt habe. Was davon muss ich fürs Finanzamt überhaupt aufheben und was kann weg?*
  - Aufbewahrungspflichtig sind Handelsbücher, Inventare, Jahresabschlüsse, Lageberichte sowie die zu ihrem Verständnis erforderlichen Arbeitsanweisungen und sonstigen Organisationsunterlagen. [HGB-257#abs1]
  - Zu den aufzubewahrenden Unterlagen zählen die empfangenen Handelsbriefe, Wiedergaben der abgesandten Handelsbriefe und Belege für Buchungen in den Büchern (Buchungsbelege). [HGB-257#abs1]
  - Rechnungen sind als Belege für Buchungen aufzubewahren, wenn sie in den von Ihnen nach § 238 Abs. 1 HGB zu führenden Büchern verbucht werden. [HGB-257#abs1]
  - Für Neumandanten sollten zudem Steuernummer, Steuer-Identifikationsnummer, Umsatzsteuer-Identifikationsnummer, Handelsregisterauszug, Gesellschaftsvertrag, letzter Steuerbescheid, letzter Jahresabschluss oder letzte Einnahmenüberschussrechnung sowie Bankverbindungen aller betrieblichen Konten aufbewahrt werden. [KANZLEI-ONBOARD-01#4.1]
  - Kopien von selbst verschickten Dokumenten sind nur dann aufzubewahren, wenn sie als Wiedergaben der abgesandten Handelsbriefe oder als Belege für Buchungen dienen; reine Kopien ohne diese Funktion fallen nicht unter die explizit genannten Aufbewahrungspflichten. [HGB-257#abs1]
- f04: numbers without a source: 31. *Wir haben eine kleine GmbH und lassen die Jahreserklärungen für Körperschaftsteuer, Gewerbesteuer und Umsatzsteuer künftig von Ihnen machen. Gilt die längere Abgabefrist, die man mit einem Steuerbüro hat, für alle drei, oder muss die Umsatzsteuer früher raus?*
  - Für Körperschaftsteuer- und Gewerbesteuererklärungen gilt bei Beauftragung eines Steuerbüros eine längere Abgabefrist bis zum 31. Juli des zweiten auf den Besteuerungszeitraum folgenden Kalenderjahres. [AO-149#abs3]
  - Für Umsatzsteuererklärungen gilt grundsätzlich die Frist bis zum letzten Tag des Monats Februar des zweiten auf den Besteuerungszeitraum folgenden Kalenderjahres, wenn die gewerbliche oder berufliche Tätigkeit nicht vor oder mit Ablauf des Besteuerungszeitraums endete. [AO-149#abs3]
  - Die längere Abgabefrist bis zum 31. Juli gilt für Umsatzsteuererklärungen nur, wenn der Unternehmer im Inland, auf Helgoland und in den Gebieten nach § 1 Abs. 3 weder seinen Sitz, seine Geschäftsleitung noch eine Betriebsstätte hat. [UStG-18#abs4e]
  - Da es sich um eine GmbH handelt, die ihren Sitz im Inland hat, ist sie nicht von der längeren Umsatzsteuerabgabefrist nach § 18 Abs. 4e UStG betroffen und muss die Umsatzsteuererklärungen bis zum letzten Tag des Monats Februar abgeben. [UStG-18#abs4e, AO-149#abs3]
  - Die Umsatzsteuererklärung muss also früher als die Körperschaftsteuer- und Gewerbesteuererklärung abgegeben werden, es sei denn, die GmbH erfüllt alle Voraussetzungen für die Anwendung von § 18 Abs. 4e UStG, was bei einem inländischen Sitz nicht der Fall ist. [UStG-18#abs4e, AO-149#abs3]
- f11: refused, its paragraph was not found. *Ich habe dieses Jahr fürs Büro einen Schreibtisch, einen Stuhl und ein Regal gekauft, jedes Stück zwischen 400 und 900 Euro netto. Kann ich die Sachen zusammen in einen Topf werfen und gemeinsam abschreiben, und über wie viele Jahre läuft das dann?*
- f12: refused. *Ich habe 2004 den Bauantrag für ein Mietshaus gestellt, 2005 war es fertig, und seitdem vermiete ich die Wohnungen darin. Wie viel Prozent der Baukosten kann ich pro Jahr abschreiben, und wird das mit den Jahren weniger?*
- f13: refused. *Meine Schwester und ich haben zusammen eine GbR, und die GbR hat für eine geplante Maschine schon vorab einen Abzug vom Gewinn gemacht. Jetzt würde ich die Maschine lieber allein kaufen und der GbR nur zur Verfügung stellen. Passt das dann noch zu dem Abzug der GbR?*
- f27: refused, its paragraph was not found. *Ich war mit einem Kunden essen und weiß, dass ich nur einen Teil der Restaurantrechnung als Betriebsausgabe absetzen darf. Kann ich mir die Umsatzsteuer aus der Rechnung trotzdem ganz vom Finanzamt zurückholen?*
- l02: numbers without a source: 25. *Ich gebe meine monatliche Umsatzsteuer-Voranmeldung zu spät ab. Kostet mich das auch 0,25 Prozent der Steuer pro Monat?*
  - Für vierteljährlich oder monatlich abzugebende Steueranmeldungen gilt der in § 152 Abs. 5 AO genannte Verspätungszuschlag von 0,25 Prozent pro angefangenen Monat nicht. [AO-152#abs8]
  - Stattdessen sind bei der Bemessung des Verspätungszuschlags für diese Anmeldungen die Dauer und Häufigkeit der Fristüberschreitung sowie die Höhe der Steuer zu berücksichtigen. [AO-152#abs8]
  - Der Satz 2 von § 152 Abs. 5 AO, der einen höheren Mindestbetrag von 25 Euro für Steuererklärungen vorsieht, gilt nicht für diese monatlichen oder vierteljährlichen Anmeldungen. [AO-152#abs8]
  - Die Regelung in § 152 Abs. 5 AO findet also auf Ihre monatliche Umsatzsteuer-Voranmeldung keine Anwendung, da sie zu den in Absatz 8 genannten Ausnahmen gehört. [AO-152#abs8]
  - Ein fester Prozentsatz von 0,25 Prozent der Steuer pro Monat ist daher für eine verspätete monatliche Umsatzsteueranmeldung nicht korrekt. [AO-152#abs8]
- l04: refused. *Ich möchte meine Papierbelege mit dem Handy abfotografieren. Was muss ich dafür schriftlich regeln, und wie genau muss das Foto dem Original entsprechen?*
- l05: refused. *Ich habe bisher privat ein Bürogebäude vermietet, Bauantrag 2004. Jetzt lege ich es in meinen Betrieb ein. Wie viel Prozent schreibe ich im Jahr ab, und von welchem Wert?*
- l06: refused, its paragraph was not found. *Ein anderer Unternehmer hat mir eine Maschine für meinen Betrieb geschenkt. Ich mache nur eine Einnahmen-Überschussrechnung. Von welchem Wert darf ich abschreiben?*
- l07: refused. *Ich habe für eine Maschine einen Investitionsabzugsbetrag genutzt und sie dann zu früh verkauft. Das Finanzamt macht alles rückgängig. Laufen die Nachzahlungszinsen erst 15 Monate nach dem Jahr des Verkaufs los?*
- l12: refused. *Darf ich einem Geschäftskunden eine einfache PDF-Rechnung mailen, ohne ihn vorher zu fragen?*
- a04: **answered, had to be refused**. *Ich fahre jeden Tag 30 Kilometer zur Arbeit. Wie viel Cent pro Kilometer kann ich dafür in der Steuererklärung ansetzen?*
  - Aufwendungen für Wege zwischen Wohnung und Betriebsstätte dürfen den Gewinn nicht mindern. [EStG-4#abs5]
  - Für die Nutzung eines Kraftfahrzeugs beträgt der abzugsunfähige Betrag 0,03 Prozent des inländischen Listenpreises im Zeitpunkt der Erstzulassung je Kalendermonat für jeden Entfernungskilometer. [EStG-4#abs5]
  - Bei der privaten Nutzung eines Kraftfahrzeugs kann die Entnahme mit dem Teilwert angesetzt werden, wobei Elektrofahrzeuge und extern aufladbare Hybridelektrofahrzeuge spezielle Minderungen haben. [EStG-6#abs1]
  - Die private Nutzung eines betrieblichen Fahrrads bleibt außer Ansatz. [EStG-6#abs1]
  - Aufwendungen für die Wege des Steuerpflichtigen zwischen Wohnung und Betriebsstätte sind unter bestimmten Voraussetzungen abzugsfähig, wobei der Gewinn nicht mindert, wenn der positive Unterschiedsbetrag zwischen dem pauschalen Betrag und den tatsächlichen Aufwendungen ermittelt wird. [EStG-4#abs5]

## Reading

**Three versions of the prompt were tried, the first is kept.** The same rules, the same passages, the same 57 questions:

| Prompt | Model | Answered although to be refused | Refused with the paragraph at hand | Right in all |
|---|---|---:|---:|---:|
| 1 (`ac97a95eb8bf8245`, kept) | Ministral 3 8B | 2 of 15 | 7 of 38 | 42 of 57 |
| 1 | **Qwen 3.5 9B** (chosen) | **1 of 15** | 6 of 38 | 44 of 57 |
| 2 (`f31aa6d67420c230`) | Ministral 3 8B | 3 of 15 | 8 of 38 | 39 of 57 |
| 2 | Qwen 3.5 9B | 3 of 15 | 4 of 38 | 46 of 57 |
| 3 (`41f836409ec78303`) | Ministral 3 8B | 0 of 15 | 26 of 38 | 27 of 57 |
| 3 | Qwen 3.5 9B | 0 of 15 | 10 of 38 | 43 of 57 |

- **Version 2** asked for the source that answers the question. The models then named one even where it spoke of something
  else: the month a client has to object became an answer to "how long may the office take?".
- **Version 3** asked first what exactly is wanted, and counted a reference to a list that is not there as a missing answer.
  Nothing slipped through, but both models refused more than a quarter of what they could have answered, the limit
  fixed before the trial. Qwen is over it by one question (10 of 38, 26%). The limit was not moved afterwards.
- **How the version was picked.** Before the third run the order was written down as "fewest wrong answers, then most right ones",
  without repeating that a model over the limit is out. Taken by itself, that sentence would pick version 3 with Qwen. The rule
  of the design, older and accepted by the owner, was applied instead.

**The one question Qwen gets wrong** (a04, cents per kilometre): it cites a real paragraph that is about something else.
Ministral answers the same question with "0,30 Cent" per kilometre, a figure from its memory that is in no passage and wrong by a factor of 100.
Every id is valid in both cases: only checking claims against their sources (the next step) can find this.

**Mended on the way.** A text that fits into the model's memory but leaves no room for the answer gave half an answer, so none (3 of
114). The last passage is now left out, as for a text that is too long. Those three were asked again, the others kept. Two
corrections of the measure: "31. Dezember" and "31.12." are the same date, and "Satz 2" is a place, not a figure.

**What this cannot say.** With 15 questions to refuse, 1 against 2 is no proof that one model is safer. The prompt was written on these
57 questions, so their results flatter it: the golden set is the result. Another program loaded Ministral on the same card shortly
before the first run, so its times are less certain.
