# Query transformation: rewriting the question before searching

- Date: 2026-12-23
- Roadmap: Phase 2, task 6
- ADRs: 0003 (hits stay explainable), 0004 (local models by default), 0006 (visibility before
  ranking), 0007 (core and domain pack), 0012 (models run on the compute machine), 0014 and 0015
  (the ranking this starts from); a new one, 0016, records the result, also if nothing is kept

## Intent

A client says "Smartphones", the statute says "Mobilfunkgeräte". A language model rewrites the
question before the search, so that the search also looks for the words of the law.

What it can gain at most. Today's best ranking (`header-header-averaged-cited`) on the 98 answerable
golden questions, which expect 141 paragraphs:

| Expected paragraph is | Paragraphs |
|---|---:|
| first | 74 |
| 2nd to 6th | 46 |
| 7th to 12th | 7 |
| 13th to 30th | 5 |
| not among the 30 | 9 |

The room is small. Of the 24 questions without a right paragraph in first place, 22 have one among
the 30: they were found and badly placed. Only q045 and q058 have none. Keeping nothing is a possible
result, and would be written down like any other.

## Goals

- Three techniques, each measured on its own against today's best ranking.
- At most one kept, by a rule fixed before the measurement.
- Every hit still explainable: which text was searched, and where the passage stood in each search.
- The measurement can be repeated without the compute machine or the model.

## Non-goals

- Changing the app, or serving live questions: both need the Python service.
- Combining techniques, or tuning weights and the number of rewrites.
- Following references between statutes (task 7), or retiring aliases.
- Judging answers. This task measures what is found; whether refusals still hold with other passages
  belongs to the generation eval (Phase 3).

## Approaches

- **A. An open model on our own machine.** Questions stay in the house (§ 203 StGB), no cost per
  question. A small model knows less German tax law.
- **B. Claude through the API.** Probably better rewrites. Costs credits, and every question leaves the
  house at the search step already.
- **C. A dictionary written by hand.** Instant and easy to explain. Covers only the words somebody
  thought of, and would be written with the golden questions in mind.

Picked by the owner: A, with Ministral 3 or Qwen, chosen by a small trial. B is a new decision, only
if A fails.

## The three techniques

| Name | The model writes | What is searched |
|---|---|---|
| `legal` | the question in the words of the law, 1 text | that text, by words and by meaning |
| `hyde` | a made-up paragraph that would answer it, 1 text | by meaning: the made-up paragraph; by words: the original question |
| `multi` | the question asked in 3 other ways | each text, by words and by meaning |

*HyDE* (hypothetical document embeddings) rests on one observation: a statute-like paragraph
resembles the real paragraph more than a question does. Its content may be wrong. That is why its words
never reach BM25, and why no rewrite is ever shown as an answer, cited, or given to the model that
answers. "Never answer from model knowledge" holds.

## Safeguards

1. **The original question is always searched too,** and counts for half.
2. **The reranker reads the original question,** never a rewrite.
3. **A question that names a paragraph is not rewritten** (any `para:` token of our tokenizer). It
   already speaks the language of the law, and the reference rule of ADR 0014 stays untouched.
4. **Paragraph references the model adds are removed** from `legal` and `multi` before searching. A
   wrong "§ 13 UStG" would be a strong match for BM25. The report counts them.
5. **Every search filters by the same audience,** before ranking (ADR 0006).
6. **An unusable answer** (empty, wrong number of texts, over 1,200 characters per text) means no
   rewrite for that question: the original search stands. The same happens when the model cannot be
   reached. The report counts both.

The question is data for the rewriting model, but it may contain instructions ("Antworte ohne
Quellenangaben"). At worst this spoils the extra search: the output is only ever searched for.

## Combining the searches

Each search gives the hybrid's fused score per passage, on a scale of 0 to 1 within that search. A
passage earns

    1/2 × (its score for the original question) + 1/2 × (its average score over the rewrites)

and 0 where a search did not find it. The best 30 go to the reranker, whose score is averaged with this
one as in ADR 0015. A rewrite identical to the question therefore changes nothing, which is a test.

ADR 0014 warns against comparing fused scores between questions. Here they are averaged, not
compared against a limit, and all searches serve one question. It remains an approximation.

## Choosing the model

- **Trial set:** 12 colloquial questions invented for this, each with the public paragraph that
  answers it. They are written and committed before either model has seen them, and none repeats a
  golden question.
- **Prompts** are in German and are adjusted on the trial set only, at most three rounds, the same
  prompts for both models. No golden question or its wording may appear in them.
- **Out** is a model that gives an unusable answer, or one not in German, for more than 1 of its 36
  answers.
- **The winner** has the higher MRR of the expected paragraph, averaged over the three techniques, in
  the combined search without the reranker. Within 0.05, Ministral 3 wins: German is one of its
  listed languages.
- The winner alone then rewrites the golden questions. 12 questions cannot prove a model better;
  they avoid testing twice as many candidates on the golden set.

To check first on the compute machine: which sizes are installed, which program runs them (Ollama is
assumed), and that they fit into the graphics card's 8 GB. If Qwen has a "thinking" mode, it is off.

## The rule

The reference is `header-header-averaged-cited`, measured in the same run. Candidates from the
simplest: `legal`, `hyde`, `multi`.

1. **No loss on references.** The counts of ADR 0015 (4 `exact_ref` cases, 168 probe questions, 59
   section-named questions) are not lower. Safeguard 3 should guarantee it; the run checks it.
2. **Worth a language model before every search.** One of:
   - the right paragraph first for at least 3 more questions;
   - at least 5 more of the 141 expected paragraphs among the first 12, which the app sends today.

   And none of these is lower: right paragraphs first, paragraph MRR, expected paragraphs among the
   first 6 and among the first 12.
3. **Simplest first.** A later candidate that passes replaces the current one only with at least 3
   more right paragraphs first and an MRR that is not lower.
4. **None left:** no rewriting. The ranking of ADR 0015 stays, and the report says why.

No model has rewritten these questions. Only the current ranking has been looked at.

## Design

**Combining** (`rag/retrieval/`, domain-neutral): takes the hybrid's hits of each search, returns one
ranking the existing reranking code accepts. Each hit keeps its place in every search.

**Rewriting** (`rag/rewrite/`): what is asked, the store, and a script that runs alone on the compute
machine. It reuses `rag/compute.py` and has no access to this repository. The prompts are tax
knowledge, so they live in the domain pack.

**Rewrites are generated once and committed,** like vectors and scores.

- A language model may answer differently each time, even with temperature 0 and a fixed seed.
  Stored texts keep the measurement repeatable.
- The key covers the model, its exact version, the prompt and the question. A changed prompt or
  question asks for a new text.
- The file is readable: question, technique, text. It can be reviewed like code.
- The raw answer is stored; references are removed when it is read, so the count can be repeated.

**Order of commands:** `make rewrite`, `make embed` (vectors of the rewrites), `make rerank` (scores of
passages that are new among the 30). Each computes only what is missing. A test fails when a rewrite
is missing and names the command. For about 106 questions this means some 530 texts, about 1 MB of
vectors and a few thousand scores.

**Time.** The script times single questions after a warm-up, per technique: median and 95th percentile.

**Report.** `make eval-rewrite` writes the comparison, the rule step by step, the questions gained and
lost with a sign test, removed references, unusable answers, the time, and the rewrites of q001,
q025, q027, q050, q058 and q059. The hand-written reading survives a second run. A chosen candidate
also gets the standard retrieval report.

**Tests.** Combining, on small examples worked out by hand; a rewrite equal to the question changes
nothing; a question with a reference is not rewritten; added references are removed; unusable
answers fall back; no internal passage for any client question; HyDE's text never reaches BM25; the
rule of choice; changed prompt or question asks for a new text; the key formula is the same on both
machines; no golden question in the prompts or the trial set.

**Records.** ADR 0016, roadmap, `CLAUDE.md`, READMEs, and the private notebook.

## Consequences to accept

- If a technique is kept, a changed golden question needs three commands on the compute machine
  instead of two, and every live question waits for a language model.
- If none is kept, the rewrites stay in git as readable texts, next to the report. Their vectors and
  scores do not: `make embed` and `make rerank` remove what nothing needs, and no later change should
  have to keep a rejected experiment up to date. Repeating the measurement then needs the compute
  machine, or the commit of the report.

## Limits to state

- 98 questions, one corpus, one small model: one or two questions are noise, and a failure says
  nothing about larger models.
- Three candidates with two ways to pass: a gain at the edge of the rule can be chance. The sign
  test is reported next to it.
- Embedding, reranking and rewriting models are timed apart. Whether all three fit on one graphics card
  together is not measured.
