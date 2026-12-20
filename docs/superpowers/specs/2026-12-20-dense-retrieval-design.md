# Dense retrieval, exact search — design

- Date: 2026-12-20
- Roadmap: Phase 2, tasks 2 (first of two PRs; Chroma is the second) and 8 (contextual headers)
- Branch: `phase-2/dense`

## Intent

BM25 finds passages that share words with the question. It misses paraphrases: a client says
"Smartphones", the statute says "Mobilfunkgeräte" (ADR 0003). An embedding model turns a text into
a vector, a list of numbers, so that texts with similar meaning get nearby vectors. This PR adds
that second retriever and measures it alone, next to BM25, before anything is combined.

The owner's Mac (8 GB of memory) is too small to run the model comfortably. The vectors are
computed on another machine: an RTX 4070 laptop (8 GB) on the home network today, perhaps a server
later. The project must not depend on which one.

## Goals

- For any question whose vector is stored, a ranking of the chunks by cosine similarity, filtered
  by visibility before ranking (ADR 0006).
- A committed report: BM25 against dense, overall and by question type, with and without a header
  on each chunk. Negative results included (rule 3).
- CI measures this on every PR without the model, a GPU or the network.
- Re-running the embedding step with no change computes 0 vectors (open Phase 1 exit criterion).

Non-goals: any change to the app; embedding a live question (needs the permanent service below);
Chroma and FAISS; fusion with BM25; a hosted API benchmark; the exact-reference probe
(`rag.eval.probe_references`), which matters once the two retrievers are combined.

## Approaches

**Searching the vectors**

- **A. Exact search written by hand, Chroma in the next PR** (picked by the owner). Compare the
  question with every chunk. Readable, instant for 475 chunks, and the reference Chroma's
  approximate search is later checked against. Cost: one more PR before the store of ADR 0005.
- **B. Chroma at once.** Fewer steps, but a surprising result could come from the model or from
  the store, with nothing to tell them apart.

**Getting the vectors**

1. **A batch job on the compute machine, vectors committed** (proposed). CI needs no model, and
   everyone measures the same vectors. Cost: about 2 MB of binary in git, partly rewritten when the
   corpus changes, and a corpus change needs a run of the model before CI passes.
2. **CI downloads and caches the model.** Nothing binary in git, but 2.3 GB to cache and slow CPU
   runs on every corpus change.
3. **A permanent embedding service now.** Needed for live questions, but nothing asks any yet. It
   comes with the API, and BM25 alone answers when it is down.

## Design

**What is embedded.** Each chunk twice, each golden question once:

- `text`: the chunk's text alone;
- `header`: citation and title on a first line, then the text. "(3) Der Unternehmer kann …" does
  not say which law it belongs to; the header does.

Aliases are in neither, so the later alias experiment (task 10) can measure dense retrieval
without them. bge-m3 takes questions as they are, with no instruction in front.

**Vector store file.** Vectors are found by key: a hash of the model name, its revision and the
exact text given to the model. An edited text, title or citation therefore gets a new key, and
`Chunk.content_hash`, which covers the text only, is not used. Vectors have length 1 and are stored
as 16-bit floats (1,060 × 1,024 numbers, about 2.2 MB), next to a JSON file with the keys, the
model and its revision. The path is a setting of the domain pack. Generated: never edited by hand.

**Embedding step.** `make embed` on the Mac:

1. lists the texts that need a vector and drops those already stored; stops here if none is left;
2. copies the missing ones to the compute machine and runs the worker there, over SSH;
3. copies the vectors back, checks them (every key present, 1,024 finite numbers, length 1), adds
   them and removes keys nothing uses any more. The file is replaced only if all checks pass.

The host is a setting, `TAXHUB_COMPUTE_HOST=<ssh name>`. The value `local` runs the same worker on the
current machine, on the GPU if there is one, else on the CPU. Without a value, step 2 stops and says
so: a 2.3 GB download must not start by surprise. No address or machine name is in the code.

**Worker.** One self-contained Python file that lists its own dependencies, run with `uv`. The
compute machine needs no copy of the repository. It loads `BAAI/bge-m3` at the pinned revision
`5617a9f61b` with sentence-transformers, and refuses a text longer than the model's 8,192 tokens
instead of cutting it silently. The service itself only gains NumPy, not PyTorch.

**Search.** `services/rag/rag/retrieval/dense.py`:

- `DenseIndex(chunks, vectors)` and `search(question_vector, visible, top=25)`. As in BM25,
  `visible` has no default, an unknown value is an error, and an empty set returns nothing.
- Hidden chunks are removed before any score is computed. Unlike BM25, a cosine score depends on
  the question and one chunk only, so internal documents have no influence on public ones.
- Equal scores keep corpus order.
- A hit has a chunk and a similarity, with no contribution per word: that is all a dense score can
  explain. The trace will show it as such, next to the BM25 words.

**Eval.** `python -m rag.eval.run_dense` writes `dense-text` and `dense-header`, each case searched
as its audience. `make eval-dense` and CI score them with `bm25-py` as baseline. The report gains:

- a comparison by question type, one column per run;
- the cases only one retriever puts first. If they are many, combining the two can help.

Rule for the header, fixed before measuring: it is kept if document MRR rises and span MRR does not
fall. Otherwise the report gives both and the question stays open for the hybrid. With 110
questions, a difference of two or three cases is described as noise.

**Data protection.** The compute machine receives the corpus (public law and synthetic handbook) and
the golden questions, over SSH on the local network. No client data, nothing to a third party. The
model is downloaded once from Hugging Face. A new ADR records where vectors are computed and why
they are committed.

**Tests**, none needing the model:

- search: order worked out by hand on tiny vectors, hidden chunks never returned and without
  influence, empty set, empty index, ties;
- keys: change with the text, header, model and revision; stable otherwise;
- embedding step with a fake worker: only missing texts are sent, nothing is sent the second time,
  bad answers (missing key, wrong size, not finite) leave the file untouched;
- the committed file has exactly the keys the corpus and golden set need, so a stale file fails CI
  with the command to run;
- on the real corpus: no client case gets an internal chunk.

The keys prove which text a vector was asked for, not that the model computed it well. The report's
scores are the check on that.

## Setup on the compute machine

Needs the owner's approval with this document: install `uv`, then about 10 GB (estimate) for
PyTorch with CUDA and the model. 18 GB are free. Both can be deleted again after a run.

## Left to the builder

File names, batch size, exact package versions and the CUDA build, the layout of the JSON file.
`CLAUDE.md`, the roadmap and the learning notebook are updated at the end.
