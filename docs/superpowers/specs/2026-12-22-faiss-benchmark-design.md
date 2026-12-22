# FAISS benchmark: exact, HNSW and IVF indexes on real German law

- Date: 2026-12-22
- Roadmap: Phase 2, task 3
- ADRs: 0005 (Chroma in the app, FAISS as a benchmark), 0007 (core and domain pack), 0012 (vectors
  computed elsewhere)

## Intent

Show, with numbers, what an approximate vector index buys and what it costs: recall against speed,
memory and build time. ADR 0005 is "to be confirmed by the Phase 2 benchmark"; this is it. It is
also a learning goal of the owner, so the code stays readable and the report explains itself.

475 sections cannot show it: a probe on them found the exact search as fast as any index
(0.05 ms). The benchmark therefore needs about 50,000 passages, and they must be real ones.

## Goals

- One table per collection size (475, 5,000 and 50,000; each contains the smaller one) with, per
  index and setting: recall@12 and recall@25 against the exact search, median and 95th percentile
  query time, build time, index size in memory.
- An answer to: from what size does an approximate index pay off here, and at what loss?
- A verdict on ADR 0005, confirmed or not.

## Non-goals

- Changing what the application uses, or adding FAISS to it.
- Answer quality: recall here means "same passages as the exact search", not "right passages".
- Adding the downloaded laws to `corpus/`. They are benchmark material only.
- Filtering by visibility inside FAISS, compressed indexes (PQ), graphics-card indexes.

## Anti-goals

- Conclusions drawn from made-up vectors. In the probe, vectors mixed from ours plus noise gave
  HNSW a recall of 0.74 at 50,000; that may say more about the noise than about HNSW.
- Large files in git: texts and vectors stay in `services/rag/.cache/`, already ignored.

## Approaches

- **A. Synthetic vectors.** No download, no compute machine, but see the first anti-goal.
- **B. Real statutes, embedded on the compute machine** (picked by the owner). Credible for German
  law. Cost: a downloader, and the measurement cannot be repeated from the repository alone.
- **C. The 475 sections only.** Would only show that nothing differs.

## Design

**Source.** `gesetze-im-internet.de`, the official federal site: a catalogue (`gii-toc.xml`, 6,162
texts on 2026-12-22) and one zipped XML file per law. Statutes are public domain (§ 5 UrhG).

**Which laws.** First 33 major ones, in this order (4.8 MB zipped, sizes read on 2026-12-22):
`bgb hgb zpo stpo estg ao_1977 ustg_1980 kstg_1977 gewstg erbstg_1974 grestg_1983 sgb_4 sgb_5
sgb_6 sgb_11 aktg gmbhg inso stgb stberg vag_2016 kagb famfg arbgg bimschg aufenthg_2004
estdv_1955 ustdv_1980 astg umwstg_2006 fgo vwgo gg`. Then the rest of the catalogue in the order of
the SHA-256 of their names, an arbitrary but repeatable order, until 50,000 passages are reached.
The download stops at 100 MB whatever happens. One request at a time, with a pause between them
and a generic client name; files already in the cache are not fetched again.

**Passages.** One per paragraph (Absatz) of a section. Left out and counted: duplicates, texts under
40 characters ("(weggefallen)"), and texts over 8,000 characters (large tables, which could exceed
the graphics card's memory).

**Vectors.** `compute_on()` of `rag/embed/update.py`, unchanged: same model, same worker. The answer
goes through the same checks. The queries are the 110 golden questions, whose vectors are committed.
This is the only step that needs the compute machine; everything before and after runs on the laptop.

**Indexes** (`faiss-cpu`, inner product on unit vectors, one thread for queries):
- Flat: the exact reference;
- HNSW: 16 neighbours, `efConstruction` 100, `efSearch` 50, 100, 200, 400;
- IVF: about √n groups, `nprobe` 1, 4, 8, 16, 32.

HNSW and IVF are built three times with the passages in a different order, because one build
says little (learned with Chroma); the report gives the lowest and highest recall.

**Where the code goes.** The downloader knows German law, so it belongs to the pack:
`domains/steuer/benchmark_laws.py`. The benchmark is generic: `rag/eval/index_benchmark.py` takes
vectors and queries and knows nothing of laws. `faiss-cpu` is a development dependency.

**Reproducibility.** Laws change. A committed manifest, `eval/datasets/faiss-benchmark-laws.json`,
records each law used with the SHA-256 of its file, its passage count and the download date.

**Tests and CI.** Unit tests on a small XML sample and on small random vectors; no network, no
compute machine. The benchmark itself does not run in CI: its vectors are not in the repository.

**Report.** `eval/reports/<date>-faiss-index-benchmark.md`, tables plus a reading written by hand,
including what does not generalise (one laptop, one model, 110 questions, mostly about tax).

## Left to the builder

Pause between requests, exact XML elements that make a paragraph, layout of the cache folder.
