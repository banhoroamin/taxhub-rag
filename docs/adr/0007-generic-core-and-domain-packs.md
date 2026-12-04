# 0007. A domain-agnostic RAG core, with tax law as the first domain pack

- Status: Accepted
- Date: 2026-12-04
- Roadmap: D7, Phases 1–7 (cross-cutting)

## Context

Most of what makes TaxHub trustworthy is not specific to tax law: citations validated server-side,
refusal and escalation when the corpus does not cover a question, a visibility filter applied before
ranking, an extractive fallback, timeouts, and an evaluation harness that measures every change.
Any regulated domain needs the same guarantees (law, insurance, health, compliance). The question is
whether to build a reusable RAG base and use TaxHub as one application of it.

Two forces pull in opposite directions:

- **Reuse.** If tax-specific knowledge (prompts, categories, citation format, German tokenizer) is
  scattered through retrieval and generation code, the core can never be reused, and the boundary is
  expensive to draw later.
- **Premature abstraction.** A generic framework designed before a second use case exists is built
  on guesses: flexible where nothing will change, rigid where something will. The portfolio's
  strength is depth on one hard domain; a generic RAG framework on its own is not distinctive.

The Python service is still almost empty (only `rag/eval/`). Drawing the boundary now costs little;
moving code across it after Phases 1–3 would not.

## Decision

1. **One core, one pack, one repository.** `services/rag/rag/` is the core and stays
   domain-agnostic: ingestion, chunking, retrieval, generation, grounding, evaluation, API. Tax law
   becomes the first **domain pack** in `services/rag/domains/steuer/`. No separate repository or
   published package for now.
2. **Dependency rule.** The core never imports a domain pack. The active pack is chosen by
   configuration at startup (`RAG_DOMAIN=steuer`) and handed to the core through a typed interface
   (`DomainPack`). A test fails the build if any module under `rag/` imports `domains`.
3. **What a pack provides:**
   - corpus and golden-set locations (today `corpus/` and `eval/datasets/golden.jsonl` at the repo
     root, unchanged; rule 5 still applies);
   - language: which text analyzer to use (see 4);
   - tiers and default visibility (fail closed, ADR 0006);
   - audience profiles and their system prompts, stored as files, not as strings in code;
   - intake categories for request triage;
   - citation formatting (`UStG-19#abs3` → "§ 19 Abs. 3 UStG") and source URLs.
4. **Language is not domain.** Text analysis lives in the core under `rag/lang/` (`de.py` holds the
   German tokenizer, ported with the parity test from ADR 0003). A German medical or legal pack
   would reuse it; a pack only says which language it uses.
5. **Guarantees live in the core, not in packs.** Citation validation, the refusal and escalation
   path, the visibility pre-filter, the fallback chain and timeouts are core behaviour. A pack can
   configure them (wording of an escalation, which profiles exist) but cannot disable them.
6. **The core is tested without tax law.** Core unit tests run against a tiny synthetic fixture pack
   (a few neutral documents and questions). Quality is measured per pack, with that pack's golden
   set.
7. **Generalise on demand only.** A configuration point is added to the core when the tax pack needs
   it, not in anticipation of an imagined domain. The tax pack is the only customer until a second
   one exists.
8. **Proof, then extraction.** Phase 7 (stretch): a small second pack on a public corpus, with
   15–20 golden cases, built with zero core changes. A core change needed at that point is recorded
   as a finding, not hidden. The core is extracted into its own package or repository only when a
   real second project needs it.

## Alternatives considered

- **Build a generic framework first, in its own repository, then TaxHub on top.** Clean on paper,
  but the interface would be designed without a second use case, and two repositories double the
  release work before anything is reused.
- **No separation; extract later if needed.** Cheapest today. In practice, domain knowledge leaks
  into every module in Phases 1–3, and the extraction becomes a rewrite.
- **Build on LangChain or LlamaIndex.** Faster to start, but each step becomes a library call that is
  hard to explain in a trace (rule 4), and the project's purpose includes understanding the
  algorithms by implementing them.

## Consequences

- About one extra day, spread over Phases 1–3: the `DomainPack` interface, the fixture pack, the
  import rule test, and prompts stored as files.
- Every new core feature has to answer one question in review: is this core behaviour or tax
  knowledge? Tax knowledge goes into the pack.
- The Next.js UI is not covered by this decision. It stays the TaxHub interface, in German.
- Corpus and golden set stay where they are. They move under the pack only if a second domain needs
  its own corpus in this repository.
