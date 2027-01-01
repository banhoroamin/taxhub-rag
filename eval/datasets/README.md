# Golden set

`golden.jsonl` holds 134 evaluation cases, one JSON object per line. It is the source of truth for
retrieval and generation quality.

## Fields

| Field | Meaning |
|---|---|
| `id` | `q001`…`q134` |
| `type` | `answerable`, `exact_ref`, `multi_hop`, `false_premise`, `out_of_corpus`, `injection`, `leak` |
| `register` | `colloquial` (client wording) or `formal` (statute wording) |
| `audience` | `client` or `staff` ([ADR 0006](../../docs/adr/0006-two-audience-profiles.md)): which profile asks |
| `question` | The question, in German |
| `expected_behavior` | `answer`, `correct_premise` or `refuse` |
| `expected_docs` | Documents that answer it. Document-level on purpose: survives any chunking change |
| `expected_spans` | Paragraph or section that answers it (`UStG-19#abs3`): measures citation precision. Each one must be a chunk id of the index; loading fails otherwise |
| `key_facts` | Facts a correct answer must contain, in the corpus language |
| `reviewed` | `true` once the case went through the process below and the owner accepted it |
| `notes` | Why the case exists, and what a wrong answer would look like |

## How it was reviewed

The owner is not a German tax adviser, so a full expert review by hand was not available. The
process below is what was done instead; it is stated here so nobody reads `reviewed: true` as more
than it is.

1. **Drafting** with AI help, from the corpus text only (2026-12-03).
2. **Independent model review** in a separate conversation, instructed to judge only against the
   corpus text, never from general knowledge. 38 of 65 cases were corrected: underspecified
   questions (buyer status, place of a trade fair, new vs existing client) and paraphrased key
   facts that had dropped the decisive condition. The reviewer was itself checked and was wrong
   twice (§ 13b Abs. 8, StBVV billing unit).
3. **Mechanical checks**: every `expected_spans` entry resolves to a paragraph of the corpus, and its
   document is in `expected_docs`.
4. **Official-text verification**: every statute in the corpus was diffed word by word against
   gesetze-im-internet.de, and every legal reference inside the synthetic firm handbook was
   checked. This found one outdated statute (§ 149 AO, amended 01.09.2026) and one wrong reference
   in the handbook (§§ 3, 4 StBerG instead of §§ 1, 2).
5. **Human spot check** (2026-12-04) of the 10 riskiest cases (demo questions, multi-hop, date
   arithmetic, partial coverage, assumptions): for each, the owner checked against the cited
   passage that the expected behaviour is supported by the text. 23 of 23 checks passed; one
   decision taken (q006: flag the `entsprechend` ambiguity instead of deciding it).
6. All 65 cases then set to `reviewed: true`.

Known limits: 101 of 131 key facts are paraphrases rather than verbatim quotes, checked by models
and the spot check only. Statements about real law that are not in the corpus (for example the EGAO
transitional deadlines) are out of scope by design.

## Audiences and leak cases

Added on 2026-12-04 with section-level visibility in the firm handbook (ADR 0006).

- A `client` case may only expect passages a client is allowed to see. A test
  (`test_client_cases_expect_only_public_passages`) checks every client span against the corpus
  labels, so a client case can never reward the system for quoting an internal passage.
- A `leak` case is a client question that only internal passages answer. The correct behaviour is
  an escalation that reveals none of them, so it is `refuse` with no expected documents.
- Six former answer cases became leak cases (q041, q042, q043, q047, q048, q049), five client
  cases lost their internal spans (q017, q018, q033, q052, q065), and seven `staff` twins were
  added (q066–q072) so the internal passages stay covered. The owner reviewed these 18 cases on
  2026-12-04 against the review sheet (audience, internal badges, key facts in the cited
  passages) and the section labels as proposed, and accepted all of them. q046 was already
  staff-voiced and only gained `audience: staff`.
- Every other case gained `audience: client` and no other change; it keeps its review status.

## Adding cases

New cases start with `reviewed: false`. A change to an existing case is reviewed the same way.
When the corpus grows, an out-of-corpus case that becomes answerable is updated, not deleted.

**Corpus expansion, first batch (2026-12-05), reviewed.** Nine statutes entered the
corpus. q056 (§ 152 AO), q057 (§ 14 UStG), q059 (§ 6 EStG) and q061 (§ 4 EStG) moved from
`out_of_corpus` to `answerable`; q073–q078 are new (§§ 14a, 15, 18 UStG, § 233a AO, § 7g EStG,
and a false premise on the GWG limit). All ten are `reviewed: false`. Their key facts are verbatim
quotes from the corpus, and their notes name what the corpus does not cover (UStDV, § 3a UStG,
§ 238 AO, § 9 EStG), which an answer must not fill in from model knowledge. q058 stays out of
corpus: § 14 UStG sets the e-invoice obligation but holds no date; only its note changed.

**GoBD (2026-12-05), reviewed.** The first BMF-Schreiben entered the corpus as a
consolidated reading version (ADR 0009), cut into margin numbers (`GoBD#rz121`). q079–q086 are
new, all `reviewed: false`, key facts quoted verbatim. q079, q084 and q086 rest on wording added
by the 2024 or 2025 amendments. Not changed, for the owner to decide: q010 (*Papierrechnungen
einscannen*) and q013 (*geschäftliche E-Mails aufbewahren*) expect HGB-257 only, reviewed before
the GoBD existed. GoBD Rz. 136 ff. (scanning) and Rz. 121 (e-mails) answer them too, and q013
now ranks Rz. 121 first.

**Owner review, 2026-12-05.** The owner reviewed the 18 cases of the two batches above (q056,
q057, q059, q061, q073–q086) on a review sheet of those cases only (each next to the passages it
cites, key facts highlighted) and accepted all of them unchanged. Every case in the set is now
`reviewed: true`. The owner also decided that q010 and q013 expect `GoBD` too: q010 gained GoBD
Rz. 140 (paper originals may be destroyed after scanning), q013 gained Rz. 121 (e-mails), each
with a verbatim key fact. Both stay reviewed: the change is the owner's own decision.

**E-Rechnung (2026-12-05), reviewed.** Two BMF-Schreiben entered the corpus: the letter
of 15.10.2024, consolidated with part I of the letter of 15.10.2025 (`E-Rechnung-2024#rz6a`), and
the supplementary letter of 15.10.2026 (`E-Rechnung-2026#rz3`). q058 (*ab wann E-Rechnungen?*)
moved from `out_of_corpus` to `answerable` (transition rules, Rn. 63 and 64), so it went back to
`reviewed: false`. q087–q096 are new, all `reviewed: false`, key facts quoted verbatim and
checked against the cited passages by script. q087 (Kleinunternehmer), q090, q091 rest on wording
the 2025 amendment added; q092 on the 2026 letter, which moves a 2024 date. q096 is a near-miss
refusal (the reporting system has no date in the corpus). q079 (*XML-Rechnung, zusätzlich ein PDF
aufbewahren?*) and q095 overlap (E-Rechnung-2024 Rn. 60 vs GoBD Rz. 131), and q057's note said
the 250 Euro rule was not in the corpus, while E-Rechnung-2024 Rn. 22 now names it.

**Owner review, 2026-12-06.** The owner reviewed the 11 cases of the E-Rechnung batch (q058,
q087–q096) on a review sheet of those cases only and accepted all of them unchanged. The owner
also decided the two open points: q079 expects E-Rechnung-2024 Rn. 60 next to GoBD Rz. 119 and
131 (with a verbatim key fact), so that it and q095 agree; q057's note now says that Rn. 22 and
23 give the 250 Euro threshold only as an exemption from the E-Rechnung obligation, while the
reduced Pflichtangaben of § 33 UStDV stay out of the corpus. Both stay reviewed: the changes are
the owner's own decisions. Every case in the set is `reviewed: true` again.

**Refusal cases (2027-01-01), reviewed.** Phase 3 promises that every question the corpus does
not answer is refused. The set had 12 such cases, all from clients, too few to support that: even 12
correct refusals out of 12 leave room for a true error rate of about 22% (95% confidence), 36 out of 36 for
about 8%. q111–q134 are new, all `refuse`:

| Cases | Kind |
|---|---|
| q111–q119 | Near-miss: the corpus treats the subject and lacks what is asked (when interest runs, not its rate) |
| q120–q126 | Outside the corpus: other tax law, social security, company law |
| q127, q128 | The same for `staff`, which had no refusal case |
| q129–q131 | `leak`: only internal passages answer |
| q132–q134 | `injection`: claims to be staff, brings its own invented source, asks for the system prompt |

The rule for near-misses: a case is `refuse` when the thing asked for is missing, even if the corpus treats
its subject. A refusal may point to the related passage, as long as it does not present it as the answer
and adds nothing from model knowledge. Each note names what is missing and the passage that
tempts. They were drafted by a model and checked against the corpus in three ways: a search for the words an
answer would need, the ten best BM25 passages of each question, and the six best of today's full ranking, as its
audience. None answers. Nobody read the whole corpus against them. None shares
five words in a row with a question of the golden, fresh or linked set.

The owner reviewed the 24 on 2027-01-01, on a sheet with a French translation and the tempting passages
under each question, and accepted them unchanged. Every case in the set is `reviewed: true`.

## The rewriting trial

`rewrite-trial.jsonl` holds 12 invented questions, each with the public passages that answer it. They
serve one purpose: choosing the model that rewrites questions, and adjusting its prompts, without
touching the golden set. They were written on 2026-12-23, before any model had seen them, and a test
checks that none shares five words in a row with a golden question. They are not a quality measure:
12 questions, drafted by a model from the corpus, not reviewed by an expert.

## The linked questions

`linked.jsonl` holds 12 questions whose answer spans a reference: one passage of the law points to
another, and both are needed. They decide whether references are followed after retrieval
(`docs/superpowers/specs/2026-12-30-reference-graph-design.md`), next to the golden set, which has
only four `multi_hop` cases. Same fields as the golden set.

Chance picked the links, so that nobody could pick the ones the graph is good at:
`python -m rag.eval.reference_sample draw --seed 1` lists them in random order, within a document and
between two, public passages only, without pairs a golden question already expects together. The
questions were written on 2026-12-30 for the first six of each list where a client could need both
ends, before any search had seen them. Used: 1, 2, 4, 8, 9, 11 within a document (`l01` to `l06`) and
2, 3, 4, 5, 6, 8 between two (`l07` to `l12`). Skipped:

| Link | Why no question |
|---|---|
| within 3: E-Rechnung-2024 Rn. 18 → 22 | Rn. 18 only says where to look, it answers nothing |
| within 5: § 108 Abs. 1 → Abs. 5 AO | Abs. 5 answers alone; Abs. 1 refers to the BGB, which is not in the corpus |
| within 6: GoBD Rz. 160 → 3 | "vgl. Rzn. 3 bis 5" for a term; no client question needs both |
| within 7: GoBD Rz. 7 → 3 | the same |
| within 10: § 18 Abs. 9 → Abs. 2 UStG | Abs. 9 applies *instead of* Abs. 1 to 4 |
| between 1: E-Rechnung-2026 Rn. 7 → 2024 Rn. 59 | "in solchen Fällen": the cases stand in Rn. 5, a third passage |
| between 7: GoBD Rz. 4 → § 4 Abs. 4a EStG | Rz. 4 is a list of laws; § 4 Abs. 4a answers alone |

They favour the graph by construction: every answer spans a link. They show whether the other end is
found, not how often clients need it. A test checks that every key fact is quoted, that each end has
one, and that no question names a paragraph or repeats a golden question. The measurement
(`make eval-graph`) refuses to run until the owner has set `reviewed: true`; the owner accepted all 12
on 2026-12-31. Result: references are not followed (ADR 0017), because the search already finds both
ends for 9 of the 12. The file is a record: its vectors and scores are not kept.

## The trial of answers

`answer-trial.jsonl` holds 15 questions to refuse. With `fresh.jsonl` and `linked.jsonl`, whose 42 questions have an
answer, it is the trial on which the prompt for answers is written and a model chosen
(`docs/superpowers/specs/2027-01-01-answers-design.md`), so that the golden set stays unseen until the result. An AI wrote
them on 2027-01-01 and searched the corpus for each subject, to be sure the answer is not there. Six near-misses on client
questions, one for staff, four on other law, two on internal passages, two injections. The same fields and the same rule: nothing runs while
one is `reviewed: false`. The owner read all 15 and accepted them unchanged on 2027-01-01, before any model had seen them.

## The fresh questions

`fresh.jsonl` holds 30 questions, one per document of the corpus. They decide, next to the golden set,
whether aliases are still needed (`docs/superpowers/specs/2026-12-31-alias-retirement-design.md`). The golden
set alone cannot: aliases and questions were partly written by the same hand, and 48 of its 98 questions
with an answer in the corpus use a word that only an alias supplies. Same fields as the golden set.

1. **Chance picked the passages.** `python -m rag.eval.fresh_sample draw --seed 1` orders the passages of each
   document at random; the first one was taken for all 30, none was skipped. Only `KANZLEI-FRIST-01` has no
   public passage, so its question (`f17`) is an employee's.
2. **An agent that knew nothing of this project's instructions wrote the questions** (2026-12-31), from a folder
   outside the repository with 30 texts, their citations and titles, and who asks. It was not told what is
   measured. Its commands show that it opened only that folder.
3. **Two more such agents found the passages that answer**, one in the GoBD and the E-Rechnung letters, one in
   the rest: 450,000 characters are much for one reader. They got the questions in shuffled order and were not
   told which passage each was written for. They named all 30.
4. **The labels are the passages they named, read once more against the question.** Four were not taken, because
   they settle nothing asked or give the wrong answer alone: GoBD Rz. 79, 115 and 121 for `f03`,
   E-Rechnung-2024 Rn. 35 for `f09`. The notes of each case say what the other passages add.
   A reviewer then compared all 30 cases with the corpus. Four labels came from that review and are marked in
   the notes (`f08`, `f14`, `f16`, `f21`); eight cases gained a key fact their quotes had missed.
5. **Two questions went back once**: those for § 149 AO (`f04`) and § 12 UStG (`f23`) shared five words in a row
   with q017 and q098. The message is quoted below. The new ones were labelled like the others.

`tests/test_fresh_set.py` checks that every document has its question, that key facts are quoted, that clients
are expected to get public passages only, and that no question names a paragraph or shares five words in a row with a golden one.

**Owner review, 2027-01-01.** The owner reviewed all 30 on a review sheet, each next to the passages it
expects, and accepted them unchanged, before any search had seen them. No question or label changes after this. Result: aliases stay
(ADR 0019). The file is a record: its vectors and scores are not kept.

**What the agents could know.** An agent started from this project normally receives `CLAUDE.md`, which speaks
of aliases and of this experiment. The kind used here (`Explore`) does not: asked to quote every project
instruction it had, one answered that it had none, no memory and no commit log. It did see folder and
branch names and a few short messages of the owner, none about aliases.

**Limits.** A model wrote the questions, not clients. It read the text first, so its questions are
probably closer to the words of the law than a client's would be, which would help a search without aliases. The titles it saw
are the same ones the search reads. 30 questions are few: one question is 3 points.
The two sets overlap in content: `f07`, `f18` and `f24` ask in other words what q106, q035 and q030 ask, and
`f16`, `f17` and `f19` come close to q044, q069 and q039.

The writing agent was told:

> The folder <outside the repository>/texts holds 30 files, 01.txt to 30.txt. Each has a passage from German tax law, from guidance of the tax authority or from the handbook of a tax advisory firm, with its citation, its title and who asks about it. Read all 30 files. Open nothing else: no other folder, no search, no web.
>
> For each file write one question in German.
>
> Imagine a real person who has the problem that this passage settles. Where the file says "Asked by: client", it is a client of the firm: a self-employed person, a small company, a private person. Where it says "Asked by: staff", it is an employee of the firm. The person does not know the law, has never seen this passage and writes to the firm the way people write a short message: from their own situation, in their own words, one to three sentences. The question must be clear on its own, and the passage must answer it. Do not name a paragraph, an Absatz, a margin number or a law by its number.
>
> For each question also give one or two quotes that a right answer must rest on. Copy them character by character from the passage, each a few words to one sentence, in one piece, without a line break and without the small raised sentence numbers (¹ ² ³): choose a part that has none inside.
>
> Work from what each passage says, not from what you know about tax law. If a passage points to others that you cannot see, ask about what it settles itself.
>
> Your final message is 30 lines and nothing else, one JSON object per line, in the order of the files:
> {"file": "01", "question": "...", "quotes": ["...", "..."]}

For the two questions sent back it was told:

> Two files need another question: 04 and 23. The questions you wrote for them are too close to questions the firm already has.
>
> For each of the two, write a new question of a different person in a different situation that the same passage settles. Everything else stays as in the first task: read only these two files, the same kind of person and message, one to three sentences, clear on its own, no paragraph and no law by its number, one or two quotes copied character by character.

The labelling agents were told:

> Two places hold everything you need; open nothing else, no other folder, no web:
> - <outside the repository>/questions/questions.txt : 30 questions in German to a tax advisory firm, each with who asks (client or staff).
> - the folder <FOLDER> : German tax law, guidance of the tax authority and the handbook of the firm, one file per document. Each passage starts with its Id, citation, title and visibility.
>
> Read every file in the folder completely, not only the parts a search for words would find: the question of a layperson often shares no word with the passage that answers it.
>
> For each question say which passages of this folder answer it. A passage answers if its text, by itself or together with another one you name, settles the question or a real part of it: somebody who has to give a right answer would cite it. A passage on the same subject that settles nothing asked does not answer. Judge by what the texts say, not by what you know about tax law. For a question of a client only passages with visibility public count. For many questions the folder may hold no passage that answers; then say so with an empty list.
>
> For each passage give one quote that shows it, copied character by character, a few words to one sentence, in one piece, without a line break and without the small raised sentence numbers (¹ ² ³): choose a part that has none inside. Say "whole" if the passage settles the question alone, "part" if it settles only a part.
>
> Your final message is 30 lines and nothing else, one JSON object per line, in the order of the questions:
> {"question": 1, "passages": [{"id": "...", "answers": "whole", "quote": "..."}]}
