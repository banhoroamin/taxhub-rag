# 0012. Vectors computed on a separate machine and committed

- Status: Accepted
- Date: 2026-12-20
- Roadmap: Phase 2, task 2

## Context

ADR 0004 chose a local embedding model. "Local" means that no text goes to a third party; it does
not say which machine does the work. The development laptop has 8 GB of memory, and the model alone
takes 2.3 GB on disk and needs several more to run. CI runners have no graphics card. A real
deployment would not run on a laptop either.

Every pull request must still measure retrieval (`CLAUDE.md`, rule 3), and the same measurement must
give the same numbers for everyone.

## Decision

- The model runs on a **compute machine** reached over SSH, named by `TAXHUB_COMPUTE_HOST`: today a
  PC with a graphics card on the local network, later possibly a server. `local` uses the current
  machine. No host name is in the code.
- That machine receives one self-contained script (`rag/embed/worker.py`) and the texts, and returns
  the vectors. It needs `uv`, and no copy of the repository.
- The vectors of the corpus and of the golden questions are **committed**, found by a key that
  covers the model, its revision and the exact text. `make embed` computes only missing keys. A test
  fails when the files do not match the corpus.

## Alternatives considered

- **CI downloads and caches the model.** Nothing binary in git, but slow CPU runs on every corpus
  change and a 2.3 GB cache.
- **A permanent embedding service now.** Needed once users ask questions live; nothing does yet. It
  will take the same place behind an address, with BM25 alone when it is down.
- **A hosted API.** Rejected by ADR 0004 as the default.

## Consequences

- Searching and measuring need NumPy only. The service does not depend on PyTorch.
- About 2 MB of binary in git, rewritten whenever the corpus changes.
- Whoever changes the corpus or the golden set must run the model before CI passes.
- The compute machine sees public law, the synthetic handbook and the golden questions. When live
  questions follow, it will see client data: access, encryption and logging need a decision then.
- Two graphics cards can differ in the last digits. Stored vectors are never recomputed without a
  reason, so the numbers of a report stay reproducible.
