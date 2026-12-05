> **First BMF-Schreiben: the GoBD, consolidated (PDF reader, amendments, drop-box).** The corpus
> grows from 17 documents (142 sections) to 18 (327 sections): the GoBD add 185 margin-numbered
> paragraphs (Rz.), more than half of all sections. Same index weights. Eight new cases
> (q079–q086, `reviewed: false`) ask about the GoBD. Rankings in `eval/runs/`, not committed.
>
> | | before (17 docs) | GoBD with aliases | **GoBD, no aliases (merged)** |
> |---|---|---|---|
> | 66 old graded cases: Hit@1 | **0.773** (51) | 0.712 (47) | 0.727 (48) |
> | 66 old graded cases: MRR | **0.834** | 0.796 | 0.804 |
> | 66 old graded cases: span Hit@1 | **0.379** (25) | 0.333 (22) | 0.348 (23) |
> | 8 GoBD cases: Hit@1 | – (0, not in corpus) | 0.750 (6) | 0.750 (6) |
> | 8 GoBD cases: span Hit@1 | – | 0.625 (5) | 0.625 (5) |
> | all 74 graded cases: Hit@1 / MRR | 0.773 / 0.834 (66) | 0.716 / 0.804 | 0.730 / 0.812 |
>
> **A negative result on the old cases, written down.** Adding one large document costs the
> existing questions three first places net (four lost, one gained). Per case, with the merged
> version:
>
> - **q013** (*geschäftliche E-Mails aufbewahren?*) → GoBD Rz. 121, which says when an e-mail
>   must be kept. That passage answers the question; the case's label (HGB-257 only, reviewed
>   before the GoBD existed) does not know it. A label to revisit, not a retrieval error.
> - **q019** (*per Zufall ausgewählt*) → GoBD Rz. 173 ("ausgewählte Datenfelder"): a lexical
>   distractor, one shared word.
> - **q012** (start of the retention period) and **q020** (estimated tax, still file a return?):
>   no GoBD passage in first place. The right document drops to second behind another statute
>   (AO-149 Abs. 5, AO-152 Abs. 5). The GoBD changed the collection statistics BM25 scores with:
>   the document frequency of shared words such as "Aufbewahrung", and the average section
>   length. Close ties between two statutes flipped. **q028** flipped the other way (miss → hit).
>
> **Aliases removed, measured.** A document's aliases are indexed with every one of its sections:
> for the GoBD, 185 times. "digitale Belege" put GoBD Rz. 152 above HGB-257 for *Eröffnungsbilanz
> digital speichern* (q014). Without aliases q014 is back and the GoBD cases lose nothing. A
> shorter title ("GoBD" instead of the official one) was also measured: no case changed except
> q014's alias effect, so the official title stays. Document-level aliases fit statutes with a
> handful of Absätze, not a 185-paragraph guidance. Per-section aliases (or contextual headers,
> Phase 1) are the better tool.
>
> **The GoBD cases.** Six of eight rank the GoBD first, five on the expected Rz. Misses:
> **q086** (*Zahlungsbestätigungen vom Zahlungsdienstleister*) finds nothing: the text says
> "Zahlungsabwicklungsdienst", the client says "Zahlungsdienstleister". Compound splitting does
> not make these two words match. **q083** (*Darf der Betriebsprüfer Daten herunterladen?*) ranks
> the firm handbook first; the text says "Finanzbehörde", not "Prüfer". Both are vocabulary
> mismatches, the case dense retrieval (Phase 2) is meant to address. **q082** finds the right
> chapter (Rz. 151 in the top 3) but not Rz. 153 first. q079 and q086 rest on wording added by
> the 2025 amendment: an unconsolidated 2019 text could not answer them.
>
> **Refusal cases.** Two out-of-corpus questions (q048, q055) now have a GoBD passage in first
> place, at low scores (6.4 and 5.9). The highest top-1 score among refusal cases is now 14.36 (was
> 12.98). The conclusion below holds: a threshold cannot separate them, the model judges coverage
> over the candidates.
>
> **Addendum: two labels completed (owner's decision, same day).** q010 (*Papierrechnungen
> einscannen*) and q013 (*geschäftliche E-Mails*) now expect GoBD next to HGB-257 (Rz. 140 and
> Rz. 121). Same rankings, new labels: all 74 graded cases Hit@1 0.730 → **0.743**, MRR 0.812 →
> 0.832, Hit@3 0.878 → 0.905, span Hit@1 0.378 → 0.392. q013 becomes a hit. q010 stays a miss:
> § 14 UStG ranks first, GoBD Rz. 136 third. The tables below are the run before this change.
> This is not a retrieval gain: only the labels changed, and they now say what the corpus
> holds.
>
> **What the consolidation is.** The 2019 PDF (LfSt Bayern) is extracted, and the instructions of
> the BMF letters of 11.03.2024 (Nr. 1–18, 22) and 14.07.2025 (Nr. 1–11) are applied from
> `sources/GoBD.toml`: 43 instructions, each checked against the text (an old wording that does
> not occur exactly as often as expected fails the import). Two are skipped with a reason: the
> table of contents and the Anlage, which are not in the corpus. Each changed Rz. ends with
> "[Geändert durch BMF-Schreiben vom … (Nr. …)]". The front matter calls it a "nichtamtliche
> Lesefassung, Stand 14.07.2025".

# Retrieval eval — `bm25-ts`

- Date: 2026-12-05
- System: Current app retriever: lib/bm25.ts, German tokenizer, aliases x3, titles x2, structural chunks (Absatz / handbook section)
- Corpus version: 2026-12-05 (18 documents, 327 sections)
- Cases: 74 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 18

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 74 | 0.730 | 0.878 | 0.926 | 0.812 | 0.839 |
| random ranking (expected) | 74 | 0.060 | 0.179 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `bm25-ts` |
|---|---|
| Hit@1 | 0.730 |
| MRR | 0.812 |
| Recall@5 | 0.926 |
| span Hit@1 | 0.378 |
| span MRR | 0.495 |
| span Recall@5 | 0.591 |
| chars in top 5 | 3,217 |
| chars in top 12 | 9,144 |
| client cases exposed@5 | 0.221 |
| client cases exposed@12 | 0.338 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 59 | 0.678 | 0.864 | 0.924 | 0.778 | 0.814 |
| exact_ref | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 7 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 3 | 0.667 | 0.667 | 0.667 | 0.722 | 0.686 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 62 | 0.710 | 0.887 | 0.927 | 0.801 | 0.830 |
| formal | 12 | 0.833 | 0.833 | 0.917 | 0.868 | 0.881 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 65 | 0.738 | 0.892 | 0.931 | 0.820 | 0.846 |
| staff | 9 | 0.667 | 0.778 | 0.889 | 0.750 | 0.785 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q003 | answerable | Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle? | UStG-19 | HGB-257, UStG-19, GoBD |
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | KANZLEI-ONBOARD-01, UStG-18, UStG-19 |
| q010 | answerable | Darf ich Papierrechnungen einscannen und das Original wegwerfen? | HGB-257 | UStG-14, GoBD, KANZLEI-ANNAHME-01 |
| q012 | answerable | Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie? | HGB-257 | AO-149, HGB-257, GoBD |
| q013 | answerable | Muss ich auch geschäftliche E-Mails mit Kunden aufbewahren? | HGB-257 | GoBD, KANZLEI-ANNAHME-01, EStG-4 |
| q019 | answerable | Warum wurde ausgerechnet ich per Zufall für eine frühere Abgabe ausgewählt? | AO-149 | GoBD, AO-149, UStG-13b |
| q020 | answerable | Das Finanzamt hat meine Steuern geschätzt. Muss ich trotzdem noch eine Erklärung abgeben? | AO-149 | AO-152, AO-149, UStG-18 |
| q025 | answerable | Ich bin selbständig und bekomme für mein Software-Abo eine Rechnung von einer Firma aus Irland ohne Mehrwertsteuer. Wer zahlt die Umsatzsteuer? | UStG-13b | UStG-15, EStG-6, UStG-19 |
| q026 | answerable | Gilt Reverse Charge auch für Gebäudereinigung? | UStG-13b | UStG-14a, UStG-13b, KANZLEI-FRIST-01 |
| q039 | answerable | Ich gründe gerade ein Gewerbe. Was muss ich zum ersten Termin mitbringen? | KANZLEI-ONBOARD-01 | GoBD, KANZLEI-ANNAHME-01, KANZLEI-HONORAR-01 |
| q040 | answerable | Ab wann bin ich offiziell Ihr Mandant? | KANZLEI-ONBOARD-01 | AO-149, KANZLEI-FRIST-01, KANZLEI-ONBOARD-01 |
| q044 | answerable | Können Sie direkt mit meinem Finanzamt sprechen? Ich habe bei Ihnen noch nichts unterschrieben. | KANZLEI-ANNAHME-01, KANZLEI-ONBOARD-01 | UStG-18, GoBD, AO-152 |
| q045 | answerable | Übernehmen Sie auch meinen Streit mit dem Vermieter? | KANZLEI-ANNAHME-01 | EStG-7g |
| q046 | answerable | Wir haben eine Frist verpasst. Was passiert jetzt intern? | KANZLEI-FRIST-01 | AO-152, AO-149, KANZLEI-FRIST-01 |
| q066 | multi_hop | Ein Neumandant hat in drei Wochen eine Frist beim Finanzamt. Wie gehen wir vor? | KANZLEI-ONBOARD-01, KANZLEI-ANNAHME-01 | KANZLEI-FRIST-01, GoBD, AO-149 |
| q069 | answerable | Bis wann planen wir die Einreichung der Erklärungen in beratenen Fällen? | KANZLEI-FRIST-01 | AO-149, AO-152, UStG-15 |
| q076 | answerable | Ab wann muss ich Zinsen zahlen, wenn ich Einkommensteuer nachzahlen muss? | AO-233a | AO-149, AO-233a, UStG-18 |
| q077 | answerable | Ich berate ein Unternehmen in Frankreich. Was muss ich auf meiner Rechnung beachten? | UStG-14a | KANZLEI-ANNAHME-01, UStG-14, UStG-13b |
| q083 | answerable | Darf der Betriebsprüfer selbst Daten aus unserer Buchhaltungssoftware herunterladen? | GoBD | KANZLEI-ANNAHME-01, GoBD, KANZLEI-HONORAR-01 |
| q086 | answerable | Muss ich die Zahlungsbestätigungen von meinem Zahlungsdienstleister aufbewahren? | GoBD | HGB-257, GoBD |

## Can a score threshold refuse out-of-corpus questions?

Highest top-1 score among refusal cases: **14.36** (q049: _Die Frist mit Steuerberater ist doch erst im Februar des übernächsten Jahres. Warum wollen Sie meine Unterlagen dann schon so früh?_)

A score threshold strict enough to refuse every out-of-corpus question would also refuse **35 of 74** answerable questions (47%). This is why refusal is decided by the model over retrieved candidates and verified server-side, not by a score cutoff.
