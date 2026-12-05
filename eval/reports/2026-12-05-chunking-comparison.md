> **Chunking comparison (ROADMAP Phase 1, task 3).** One retriever (`lib/bm25.ts`, title 2×,
> aliases 3×), one corpus (18 documents, 327 sections), 74 graded and 12 refusal cases, all
> reviewed. Only the cut changes. `make eval-chunking` rebuilds every run
> (`apps/web/scripts/chunking-benchmark.ts`) and this table. The app is not changed.
>
> | | structural (app) | fixed-720 | fixed-2000 | parent-child | document |
> |---|---|---|---|---|---|
> | right document first (Hit@1) | 0.743 | **0.811** | 0.757 | 0.743 | 0.743 |
> | right paragraph first (span Hit@1) | 0.392 | 0.230 | 0.500 | **0.730** | — |
> | text in the top 12 (chars) | **9,144** | 8,047 | 21,693 | 79,107 | 181,966 |
> | client cases with an internal passage in the top 12 | 0.338 | 0.312 | 0.519 | 0.779 | 0.831 |
>
> How to read the span row. A fixed window or a parent "finds" a paragraph when it **contains**
> it; a window contains a section when at least half of the section's text lies inside it. Big
> passages contain more and cost more context. Parent-child reaches 0.730 by sending the model
> 8.7 times more text (a whole § per hit). Fixed-2000 reaches 0.500 with 2.4 times more. At the
> same size as a structural chunk (fixed-720), windows contain the right paragraph far less
> often, because they cut through it.
>
> **Result 1: structure is what makes citations precise.** At equal context, structural chunks put
> the paragraph a lawyer cites first 1.7 times as often as windows of the same size (0.392 against
> 0.230). The project's claim is resolvable paragraph citations, so the app keeps structural chunks.
>
> **Result 2: fixed windows find the right document more often, and it is not a fluke.** The gain
> holds at every size from 400 to 1,400 characters (Hit@1 0.784–0.811 against 0.743). Fixed-720
> wins six cases and loses one (q013). Two explanations were tested and **rejected**:
>
> - *BM25's length normalisation favours short chunks* (47 sections are under 200 characters;
>   § 149 AO Abs. 5, 178 characters, takes first place in q012 and q040). Lowering `b` from 0.72 to
>   0.5, 0.25 and 0 moves the structural index between 0.716 and 0.757; the windows stay ahead.
>   Not the cause.
> - *A question's words are spread over neighbouring paragraphs.* Indexing each section with its
>   neighbours' text (`neighbours`, below) gives no document gain (0.730) and wrecks the paragraph
>   ranking (span Hit@1 0.149): three neighbours now share most of their text. Not the cause in
>   this form.
>
> The cause is open. Next candidates: windows give each document a number of chances
> proportional to its length, while sections follow the document's structure (22 for § 18 UStG,
> 6 for § 149 AO). And with less inherited title and aliases per character, a window may score
> on its own words.
>
> **Result 3: find with windows, cite with sections. A candidate, not a win.** `windows-then-sections`
> ranks documents with the fixed-720 windows, then returns each document's structural sections.
> Two arrangements were measured:
>
> | | structural | sections grouped by document | at most 3 per document first (in the table below) |
> |---|---|---|---|
> | Hit@1 / MRR | 0.743 / 0.832 | **0.811** / 0.854 | **0.811 / 0.868** |
> | Recall@5 (documents) | 0.939 | 0.899 | 0.939 |
> | span Hit@1 / MRR | 0.392 / 0.511 | 0.392 / **0.521** | 0.392 / 0.490 |
> | span Recall@5 | 0.594 | **0.624** | 0.482 |
> | chars in the top 12 | 9,144 | 10,416 | 13,369 |
> | client exposure@12 | 0.338 | **0.247** | 0.429 |
>
> Grouped by document, one long statute fills the list and hides the next source: q020, q025 and
> q069 lose their document from the top 5, and multi-hop q028 loses its second statute. Capping
> at three sections per document brings the sources back but pushes later paragraphs of the
> right document down and sends 46 % more text. Neither arrangement dominates the structural
> index. Two things stay unknown: whether the gain holds on more questions, and whether dense
> retrieval (Phase 2) already gives the document-level gain. So this is a candidate for the hybrid
> retriever, measured again there. The "grouped" column comes from the same script with
> `PRO_DOKUMENT = Infinity`.
>
> **Contextual chunk headers (task 8): already in the lexical index.** BM25 indexes every chunk
> with its document title and citation, twice (`lib/bm25.ts`), so "§ 19 UStG — Besteuerung der
> Kleinunternehmer" is already part of every Absatz's tokens. A header prepended to the text would
> add nothing a word-matching index can use. Its value is for embeddings, which see only the
> text they are given. It moves to Phase 2 and will be measured there.
>
> **How the evaluator changed (Python, tested).** A run may now declare its passages (length,
> visibility, the sections they contain), so windows and parents are scored on the same scale as
> sections. `--baseline` can be given several times. The app's structural run scores exactly as
> before (Hit@1 0.743, span Hit@1 0.392).

# Retrieval eval — `chunk-structural`

- Date: 2026-12-05
- System: lib/bm25.ts over the structural chunks (Absatz / handbook section / Rz.), as in the app
- Corpus version: 2026-12-05 (18 documents, 327 sections)
- Cases: 74 graded (with relevant documents), 12 refusal cases (no relevant documents, not graded here)
- Relevance: document level in the tables, section level in the span rows. Unreviewed cases: 0

## Overall

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| all | 74 | 0.743 | 0.905 | 0.939 | 0.832 | 0.852 |
| random ranking (expected) | 74 | 0.062 | 0.183 | | | |

The random row is the floor: on a small corpus, Hit@3 and Recall@5 are easy to reach by chance. Hit@1 and MRR are the meaningful numbers until the corpus grows.

## Sections, context and exposure

| | `chunk-document` | `chunk-fixed-2000` | `chunk-fixed-720` | `chunk-parent-child` | `chunk-neighbours` | `chunk-windows-then-sections` | `chunk-structural` |
|---|---|---|---|---|---|---|---|
| Hit@1 | 0.743 | 0.757 | 0.811 | 0.743 | 0.730 | 0.811 | 0.743 |
| MRR | 0.826 | 0.835 | 0.863 | 0.834 | 0.819 | 0.868 | 0.832 |
| Recall@5 | 0.912 | 0.912 | 0.919 | 0.946 | 0.946 | 0.939 | 0.939 |
| span Hit@1 | — | 0.500 | 0.230 | 0.730 | 0.149 | 0.392 | 0.392 |
| span MRR | — | 0.638 | 0.380 | 0.820 | 0.359 | 0.490 | 0.511 |
| span Recall@5 | — | 0.750 | 0.528 | 0.922 | 0.605 | 0.482 | 0.594 |
| chars in top 5 | 101,846 | 8,793 | 3,325 | 36,651 | 3,302 | 4,313 | 3,217 |
| chars in top 12 | 181,966 | 21,693 | 8,047 | 79,107 | 9,284 | 13,369 | 9,144 |
| client cases exposed@5 | 0.623 | 0.351 | 0.208 | 0.545 | 0.195 | 0.195 | 0.221 |
| client cases exposed@12 | 0.831 | 0.519 | 0.312 | 0.779 | 0.286 | 0.429 | 0.338 |

- `span` metrics compare retrieved chunk ids with `expected_spans` (the paragraph or handbook section the answer rests on); a run that returns whole documents has none.
- `chars` is the passage text in the top k, averaged over graded cases; the app sends the top 12 to the model.
- `exposed` is the share of client cases (graded and refusal) with at least one internal passage in the top k. Nothing filters by audience yet (ADR 0006): this is what the Phase 4 filter has to bring to zero. A whole document counts as internal if any of its sections is.

## By case type

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| answerable | 59 | 0.695 | 0.898 | 0.941 | 0.803 | 0.831 |
| exact_ref | 3 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| false_premise | 7 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| injection | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| multi_hop | 3 | 0.667 | 0.667 | 0.667 | 0.722 | 0.686 |

## By register

`colloquial` = how a Mandant phrases it; `formal` = statute vocabulary.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| colloquial | 62 | 0.726 | 0.919 | 0.944 | 0.825 | 0.847 |
| formal | 12 | 0.833 | 0.833 | 0.917 | 0.868 | 0.881 |

## By audience

ADR 0006. Client cases are labelled with public passages only; staff cases may expect internal ones. The retriever does not filter by visibility yet, so an internal passage ranked first for a client case counts as a miss here.

| Slice | n | Hit@1 | Hit@3 | Recall@5 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| client | 65 | 0.754 | 0.923 | 0.946 | 0.843 | 0.861 |
| staff | 9 | 0.667 | 0.778 | 0.889 | 0.750 | 0.785 |

## Top-1 misses

| Case | Type | Question | Expected | Retrieved top 3 |
|---|---|---|---|---|
| q003 | answerable | Wie lange bin ich gebunden, wenn ich freiwillig zur Regelbesteuerung wechsle? | UStG-19 | HGB-257, UStG-19, GoBD |
| q006 | answerable | Ich wohne in Österreich und möchte in Deutschland als Kleinunternehmer tätig sein. Geht das? | UStG-19 | KANZLEI-ONBOARD-01, UStG-18, UStG-19 |
| q010 | answerable | Darf ich Papierrechnungen einscannen und das Original wegwerfen? | HGB-257, GoBD | UStG-14, GoBD, KANZLEI-ANNAHME-01 |
| q012 | answerable | Wann beginnt die Aufbewahrungsfrist für einen Buchungsbeleg aus März 2025, und wann endet sie? | HGB-257 | AO-149, HGB-257, GoBD |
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
