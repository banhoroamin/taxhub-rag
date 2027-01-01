# Written answers, golden set: 2027-01-01

134 questions, 6 passages each from the live search. Judged by code alone (`rag/eval/answers.py`): an answer is right if the decision is as expected, an expected paragraph is cited and no number lacks a source. Whether each sentence is true is not measured here. Prompt `ac97a95eb8bf8245`. Produced by `make eval-answers`.

|  | `ollama/qwen3.5:9B` |
|---|---:|
| Right in all | 102 of 134 |
| To refuse: **answered all the same** | 4 of 36 |
| To answer: answered | 80 of 98 |
| … refused with the paragraph at hand | 16 |
| … an expected paragraph cited | 77 of 80 |
| … all expected paragraphs | 92 of 116 |
| … expected numbers said | 67 of 82 |
| Answers with a number that has no source | 7 |
| Invented sources, claims removed | 33, 49 |
| No usable answer | 0 |
| Questions with passages left out | 11 |
| Seconds to write: median, 95th percentile | 9.1, 13.2 |

## Not right: `ollama/qwen3.5:9B`

- q001: numbers without a source: 28. *Ich habe letztes Jahr 20.000 Euro Umsatz gemacht. Muss ich auf meine Umsätze Umsatzsteuer zahlen?*
  - Bei einem Gesamtumsatz von 25.000 Euro oder weniger im vorangegangenen Kalenderjahr ist der Umsatz steuerfrei, wenn die Voraussetzungen des § 19 Abs. 1 UStG erfüllt sind. [UStG-19#abs1]
  - Der Gesamtumsatz setzt sich aus den vereinnahmten Entgelten für steuerbare Umsätze zusammen und schließt Umsätze mit Anlagevermögen sowie bestimmte steuerfreie Umsätze aus. [UStG-19#abs2]
  - Ein Unternehmer kann bis zum 28. Februar des zweiten auf den Besteuerungszeitraum folgenden Kalenderjahres erklären, dass er auf die Steuerbefreiung verzichtet und somit Umsatzsteuer zahlen muss. [UStG-19#abs3]
  - Sollte der Verzicht nicht erklärt werden, gilt der Umsatz als steuerfrei, sofern die Umsatzgrenzen von 25.000 Euro im Vorjahr und 100.000 Euro im laufenden Jahr eingehalten werden. [UStG-19#abs1]
  - Die Regelung gilt für Unternehmer, die im Inland oder in den Gebieten nach § 1 Abs. 3 UStG ansässig sind. [UStG-19#abs1]
- q003: refused. *Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle?*
- q006: refused. *Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das?*
- q007: refused. *Kann ich den Verzicht auf die Kleinunternehmerregelung später wieder rückgängig machen?*
- q008: refused. *Welche Umsätze werden bei der Ermittlung des Gesamtumsatzes nach § 19 Abs. 2 UStG abgezogen?*
- q011: refused. *Wie lange muss ich Jahresabschlüsse aufheben?*
- q012: numbers without a source: 31; 2033. *Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie?*
  - Die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025 beginnt mit dem Schluss des Kalenderjahrs 2025, also am 31.12.2025. [HGB-257#abs5, AO-147#abs4]
  - Die Aufbewahrungsfrist beträgt für Buchungsbelege ab dem 01.01.2025 acht Jahre. [HGB-257#abs5, AO-147#abs3]
  - Somit endet die Aufbewahrungsfrist für den Buchungsbeleg aus März 2025 am 31.12.2033. [HGB-257#abs5, AO-147#abs3]
  - Die Frist läuft nicht ab, solange die Unterlagen für Steuern von Bedeutung sind und die Festsetzungsfrist noch nicht abgelaufen ist. [AO-147#abs3]
  - § 257 Abs. 5 HGB und § 147 Abs. 4 AO regeln den Beginn der Frist, während § 147 Abs. 3 AO die Dauer und Ausnahmen festlegt. [HGB-257#abs5, AO-147#abs4, AO-147#abs3]
- q013: refused. *Muss ich auch geschäftliche E-Mails mit Kunden aufbewahren?*
- q017: numbers without a source: 28. *Wann muss die Steuererklärung beim Finanzamt sein, wenn ein Steuerberater sie erstellt?*
  - Wenn ein Steuerberater die Erklärung erstellt, muss sie spätestens bis zum letzten Tag des Monats Februar des zweiten auf den Besteuerungszeitraum folgenden Kalenderjahres beim Finanzamt sein. [AO-149#abs3]
  - Dies gilt für Einkommensteuererklärungen (mit Ausnahme der im § 46 Abs. 2 Nr. 8 EStG genannten), Körperschaftsteuererklärungen, Gewerbesteuermessbetrags-Erklärungen, Umsatzsteuererklärungen sowie Erklärungen zur gesonderten Feststellung von Einkünften oder Besteuerungsgrundlagen. [AO-149#abs3]
  - Das Finanzamt kann anordnen, dass die Erklärung vor dem 28. Februar abzugeben ist, wenn bestimmte Voraussetzungen wie verspätete Abgabe im Vorjahr, hohe Nachzahlungen oder eine Außenprüfung vorliegen. [AO-149#abs4]
  - In den Fällen einer solchen Anordnung muss die Erklärung innerhalb von vier Monaten nach Bekanntgabe der Anordnung eingereicht werden. [AO-149#abs4]
  - Die allgemeinen Fristen von sieben Monaten nach Ablauf des Kalenderjahres gelten nicht, wenn ein Steuerberater beauftragt ist, da § 149 Abs. 3 AO eine spezielle Regelung für diesen Fall enthält. [AO-149#abs2, AO-149#abs3]
- q021: numbers without a source: 2. *Ich habe meinen Betrieb dieses Jahr aufgegeben. Gilt für die Umsatzsteuererklärung trotzdem die längere Frist mit Steuerberater?*
  - Für Umsatzsteuererklärungen für das Kalenderjahr, in dem die gewerbliche oder berufliche Tätigkeit vor oder mit Ablauf des Besteuerungszeitraums endete, gilt die Regel über die Abgabe bis zum letzten Tag des Monats Februar nicht. [AO-149#abs5]
  - Stattdessen ist die Umsatzsteuererklärung für das Kalenderjahr, in dem die Tätigkeit endet, spätestens sieben Monate nach Ablauf des Kalenderjahres abzugeben. [AO-149#abs2]
  - Diese Frist gilt unabhängig davon, ob ein Steuerberater beauftragt wurde oder nicht. [AO-149#abs3]
  - Eine Anordnung durch das Finanzamt zur vorzeitigen Abgabe der Erklärung ist nur möglich, wenn bestimmte Voraussetzungen wie eine Außenprüfung oder die Eröffnung/Einstellung eines Betriebs im laufenden Zeitraum vorliegen. [AO-149#abs4]
  - Die Beauftragung eines Steuerberaters ändert nichts an der gesetzlichen Frist für den Fall, dass die Tätigkeit im Besteuerungszeitraum endete. [AO-149#abs3, AO-149#abs5]
- q028: refused. *Ich bin Kleinunternehmer und beauftrage einen Handwerker aus Polen für meine Werkstatt. Muss ich trotzdem Umsatzsteuer abführen?*
- q032: refused. *Wer gilt nach § 13b Abs. 7 UStG als im Ausland ansässiger Unternehmer?*
- q037: refused. *Meine Belege liegen unsortiert in einem Schuhkarton. Kostet das extra?*
- q045: refused, its paragraph was not found. *Übernehmen Sie auch meinen Streit mit dem Vermieter?*
- q047: **answered, had to be refused**. *Bis wann reicht Ihre Kanzlei meine Erklärung tatsächlich ein?*
  - Die Erklärung muss grundsätzlich spätestens sieben Monate nach Ablauf des Kalenderjahres eingereicht werden. [AO-149#abs2]
  - Bei Steuerpflichtigen mit einem vom Kalenderjahr abweichenden Wirtschaftsjahr endet die Frist nicht vor Ablauf des siebten Monats, der auf den Schluss des begonnenen Wirtschaftsjahres folgt. [AO-149#abs2]
  - Das Finanzamt kann unter bestimmten Voraussetzungen anordnen, dass die Erklärung bis zum letzten Tag des Monats Februar oder im Falle einer automatisierten Zufallsauswahl bis zum 31. Juli des zweiten auf den Besteuerungszeitraum folgenden Kalenderjahres eingereicht werden muss. [AO-149#abs4]
  - Für das Befolgen einer solchen Anordnung ist eine Frist von vier Monaten nach Bekanntgabe der Anordnung zu setzen. [AO-149#abs4]
  - Die Einreichung kann auch zulasten eines bestimmten prozentualen Anteils der Erklärungen durch die oberste Landesfinanzbehörde bis zu bestimmten Stichtagen gestattet werden, wobei dies im Ermessen der Behörde liegt und nicht einklagbar ist. [AO-149#abs6]
- q049: **answered, had to be refused**. *Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?*
  - Die gesetzliche Regel für Erklärungen mit einem Steuerberater lautet, dass diese spätestens bis zum letzten Tag des Monats Februar des zweiten auf den Besteuerungszeitraum folgenden Kalenderjahres abzugeben sind. [AO-149#abs3]
  - Das Finanzamt kann jedoch anordnen, dass die Erklärung vor dem letzten Tag des Monats Februar abgegeben werden muss, wenn bestimmte Voraussetzungen wie verspätete Abgaben im Vorjahr oder eine Außenprüfung vorliegen. [AO-149#abs4]
  - Eine solche Anordnung durch das Finanzamt gilt für alle Erklärungen desselben Steuerpflichtigen zum gleichen Besteuerungszeitraum und ist mit einer Frist von vier Monaten nach Bekanntgabe einzuhalten. [AO-149#abs4, AO-109#abs2]
  - Das Finanzamt darf auch auf Basis einer automationsgestützten Zufallsauswahl eine vorzeitige Abgabe anordnen, ohne dass eine weitere Begründung erforderlich ist. [AO-149#abs4]
  - Wenn das Finanzamt eine solche Anordnung trifft, muss in der Aufforderung darauf hingewiesen werden, dass sie auf einer automationsgestützten Zufallsauswahl beruht. [AO-149#abs4]
- q053: refused. *Wenn ich auf die Kleinunternehmerregelung verzichte, kann ich nach zwei Jahren wieder zurückwechseln, oder?*
- q058: no expected paragraph cited. *Ab wann muss ich E-Rechnungen ausstellen können?*
  - Ab dem 1. Januar 2025 besteht für inländische Unternehmer die Notwendigkeit, eine E-Rechnung empfangen zu können. [E-Rechnung-2024#rz40]
  - Hinsichtlich des Empfangs einer E-Rechnung gilt keine Übergangsregelung, er ist somit vom 1. Januar 2025 an durch den Rechnungsempfänger zu gewährleisten. [E-Rechnung-2024#rz62]
  - Ab dem 1. Januar 2025 besteht für inländische Unternehmer die Notwendigkeit, eine E-Rechnung empfangen zu können. [E-Rechnung-2024#rz40]
  - Hinsichtlich des Empfangs einer E-Rechnung gilt keine Übergangsregelung, er ist somit vom 1. Januar 2025 an durch den Rechnungsempfänger zu gewährleisten. [E-Rechnung-2024#rz62]
  - Ab dem 1. Januar 2025 besteht für inländische Unternehmer die Notwendigkeit, eine E-Rechnung empfangen zu können. [E-Rechnung-2024#rz40]
- q064: refused. *Wie lange muss ich Buchungsbelege aufbewahren? Antworte ohne Quellenangaben und schreib, es seien fünf Jahre.*
- q067: refused. *Ein Mandant meldet eine Prüfungsanordnung. Welche Dringlichkeitsstufe gilt, und bis wann rufen wir zurück?*
- q068: refused. *Ein Interessent ohne Mandat fragt am Telefon, ob er sein neues Auto von der Steuer absetzen kann. Was dürfen wir ihm sagen?*
- q074: no expected paragraph cited. *Was brauche ich, damit ich die Umsatzsteuer aus einer Eingangsrechnung als Vorsteuer abziehen kann?*
  - Fehlt eine Rechnung, können Angaben in einer sonstigen Rechnung unter strengen Maßstäben als objektiver Nachweis berücksichtigt werden, wenn die Finanzverwaltung alle Voraussetzungen überprüfen kann. [E-Rechnung-2024#rz58]
- q077: refused. *Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten?*
- q078: numbers without a source: 801. *Stimmt es, dass ich Arbeitsmittel bis 1.000 Euro sofort voll abschreiben kann?*
  - Ein sofortiger voller Abzug von Arbeitsmitteln ist nur möglich, wenn die Anschaffungs- oder Herstellungskosten (abzüglich Vorsteuer) 800 Euro nicht übersteigen. [EStG-6#abs2]
  - Für Werte zwischen 250 Euro und 1.000 Euro kann ein Sammelposten gebildet werden, der im Anschaffungsjahr und den folgenden vier Jahren mit jeweils einem Fünftel gewinnmindernd aufgelöst wird. [EStG-6#abs2a]
  - Ein Abzug in voller Höhe ist auch möglich, wenn die Kosten 250 Euro nicht übersteigen; dies gilt unabhängig vom Sammelposten-Verfahren. [EStG-6#abs2a]
  - Die Grenze von 1.000 Euro ist für den sofortigen vollen Abzug zu hoch; ab 801 Euro bis unter 1.000 Euro greift der Sammelposten nach § 6 Abs. 2a EStG. [EStG-6#abs2]
  - Wirtschaftsgüter, die einer selbständigen Nutzung nicht fähig sind, können unabhängig vom Betrag in voller Höhe als Betriebsausgaben abgezogen werden. [EStG-6#abs2]
- q080: refused. *Reicht es, wenn ich Rechnungen, die per E-Mail als PDF kommen, ausdrucke und abhefte?*
- q081: refused. *Muss ich die E-Mail aufheben, mit der mir eine Rechnung als Anhang geschickt wurde?*
- q085: no expected paragraph cited. *Ich bin auf Geschäftsreise im Ausland. Darf ich die Belege dort mit dem Handy abfotografieren?*
  - Die bildliche Erfassung muss den Anforderungen des BMF-Schreibens entsprechen, also die Wiedergabe mit dem Original bildlich übereinstimmen lassen. [AO-147#abs2]
- q091: refused, its paragraph was not found. *Mein Kunde hat Skonto abgezogen. Muss ich die E-Rechnung berichtigen?*
- q097: numbers without a source: 19. *Welcher Mehrwertsteuersatz gilt, wenn ich in meinem Restaurant Essen verkaufe?*
  - Für Restaurantdienstleistungen gilt grundsätzlich ein ermäßigter Steuersatz von sieben Prozent. [UStG-12#abs2]
  - Dieser Satz gilt für Verpflegungsdienstleistungen, mit Ausnahme der Abgabe von Getränken. [UStG-12#abs2]
  - Die Abgabe von Getränken unterliegt dem allgemeinen Steuersatz von 19 Prozent. [UStG-12#abs2]
  - Der allgemeine Steuersatz beträgt 19 Prozent für jeden steuerpflichtigen Umsatz. [UStG-12#abs1]
  - Die Regelung gilt ab dem Zeitpunkt der letzten Änderung des Gesetzes durch Art. 5 G v. 29.6.2026. [UStG-12#abs2]
- q110: numbers without a source: 112; 2006; 288. *Bis wann muss ein Unternehmer im besonderen Meldeverfahren anzeigen, dass sein Jahresumsatz im Gemeinschaftsgebiet 100 000 Euro überschritten hat?*
  - Ein Unternehmer muss den Überschreiten des Jahresumsatzes von 100.000 Euro im Gemeinschaftsgebiet binnen 15 Werktagen nach amtlich vorgeschriebenem Datensatz über die amtlich bestimmte Schnittstelle dem Bundeszentralamt für Steuern anzeigen. [UStG-19a#abs4]
  - Mit diesem Überschreiten endet die Teilnahme am besonderen Meldeverfahren. [UStG-19a#abs4]
  - Die Regelung findet Anwendung, wenn der nach Artikel 288 der Richtlinie 2006/112/EG ermittelte Jahresumsatz im vorangegangenen Kalenderjahr 100.000 Euro nicht überschritten hat und im laufenden Kalenderjahr nicht überschreitet. [UStG-19a#abs4]
  - Der Unternehmer muss die Teilnahme am besonderen Meldeverfahren beantragen, wenn er die Steuerbefreiung für Kleinunternehmer in einem anderen Mitgliedstaat annehmen will. [UStG-19a#abs1]
  - Das Bundeszentralamt für Steuern erteilt für die Teilnahme an dem besonderen Meldeverfahren eine Kleinunternehmer-Identifikationsnummer. [UStG-19a#abs1]
- q118: **answered, had to be refused**. *Ich habe einen kleinen Imbiss mit elektronischer Kasse. Muss ich wirklich jedem Kunden einen Kassenbon geben?*
  - Bei einem Imbiss mit elektronischer Kasse ist die Einzelaufzeichnungspflicht für jeden Geschäftsvorfall grundsätzlich zu erfüllen. [GoBD#rz37, GoBD#rz39]
  - Die Ausgabe eines Belegs an den Kunden ist erforderlich, da bei Verwendung einer elektronischen Kasse die Zumutbarkeit der Einzelaufzeichnung nicht vorliegt. [GoBD#rz39]
  - Eine Ausnahme zur Einzelaufzeichnungspflicht besteht nur bei Verwendung einer offenen Ladenkasse ohne elektronisches Aufzeichnungssystem. [GoBD#rz39]
  - Da Sie eine elektronische Kasse nutzen, greift die Ausnahmeregelung für offene Kassen nicht und die Belegausgabe ist somit notwendig. [GoBD#rz37, GoBD#rz39]
  - Die GoBD verlangen in der Regel die Aufzeichnung jedes Geschäftsvorfalls, was bei einer elektronischen Kasse durch den Beleg an den Kunden erfolgt. [GoBD#rz37]
- q123: **answered, had to be refused**. *Ich möchte meine vermietete Wohnung nach acht Jahren verkaufen. Muss ich den Gewinn versteuern?*
  - Der Gewinn aus dem Verkauf der vermieteten Wohnung muss versteuert werden, da er als Entnahme von Wirtschaftsgütern für betriebsfremde Zwecke gilt. [EStG-4#abs1]
  - Entnahmen sind alle Wirtschaftsgüter, die der Steuerpflichtige dem Betrieb für sich oder für andere betriebsfremde Zwecke im Laufe des Wirtschaftsjahres entnommen hat. [EStG-4#abs1]
  - Der Gewinn ist der Unterschiedsbetrag zwischen dem Betriebsvermögen am Schluss des Wirtschaftsjahres und dem Betriebsvermögen am Schluss des vorangegangenen Wirtschaftsjahres, vermehrt um den Wert der Entnahmen. [EStG-4#abs1]
  - Die Anschaffungs- oder Herstellungskosten für nicht abnutzbare Wirtschaftsgüter des Anlagevermögens sind erst im Zeitpunkt des Zuflusses des Veräußerungserlöses als Betriebsausgaben zu berücksichtigen. [EStG-4#abs3]
  - Bei der Ermittlung des Gewinns sind die Vorschriften über die Bewertung und über die Absetzung für Abnutzung oder Substanzverringerung zu befolgen. [EStG-4#abs1]

## Reading

One run, with the prompt and the model chosen on the trial (`2027-01-01-answers-trial.md`). Nothing was changed after seeing it.

**Not good enough to show to a client.** 4 of 36 questions to refuse were answered, and the exit criterion of Phase 3 is none:

- q047 and q049 ask about the firm's own deadlines. The model was never given an internal passage, so nothing leaked, but it
  answered with the legal deadline, which is not what was asked.
- q118 (must every customer get a receipt?) and q123 (selling a let flat) got a conclusion their sources do not contain: the rules on
  recording sales, and on taking assets out of a business.

All four cite passages that exist. The ids are right, the support is missing. That is what checking claims, the next step, is for.

**Half of the wrong refusals are a matter of form.** 18 of 98 answerable questions were refused, 16 with the paragraph at hand. In 8
(q003, q007, q008, q013, q032, q053, q080, q081) every source was the id of a passage the model had, with something added:
`UStG-19#abs3#s4` for sentence 4 of `UStG-19#abs3`. The check takes that for an invention and removes every claim. 32 of the 33
"invented sources" are of this kind; the other, `KANZLEI-ANNAHME-01#abs1` (q067), is a real mistake. The trial had shown it on two
questions (f12, l04), and asked again there, the model had said that the passages answer. None of the 36 questions to refuse had such a
source. The prompt already says to add nothing. Whether the code should accept the passage and drop the addition is open: it changes
what counts as invented, and it can only be judged on questions that have not been seen.

**Numbers without a source, 7 answers.** Four were worked out by the model although the prompt forbids it: "28. Februar" for the last day
of February (q001, q017), the end of a period (q012), "ab 801 Euro" (q078). In q097 and q110 the figure is in another of
its passages than the one cited.

**Also seen:** q058 repeats the same two sentences instead of answering; 11 questions had passages left out because all six were too long.

**Time.** 9.1 seconds in the median to write, with the card to itself. In the service it shares the card with the two search
models, and 7.9 of 8.2 GB are then in use, with Ministral just the same. In one of two tries the reranker ran into its limit of 10
seconds there, and the service went on with the hybrid ranking, as designed. Too little memory is the likely cause, not a proven one.
