# Architecture Decision Records

One significant technical decision per file. A record is short: the context that forced the
decision, the options considered, what was chosen, and what it costs. Records are never rewritten
after the fact; a decision that changes gets a new record that *supersedes* the old one.

Format: lightweight [Nygard](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions)
style. Statuses: `Proposed`, `Accepted`, `Superseded by NNNN`.

| ADR | Decision | Roadmap | Status |
|---|---|---|---|
| [0001](0001-record-decisions-and-project-rules.md) | Record decisions as ADRs; revise project rules for the portfolio phase | D5 | Accepted |
| [0002](0002-python-rag-core.md) | Python service for the RAG core, Next.js for the UI | D1 | Accepted |
| [0003](0003-keep-bm25-as-hybrid-leg.md) | Keep BM25 as a first-class leg of hybrid retrieval | D4 | Accepted |
| [0004](0004-local-embedding-model.md) | Local embedding model (`BAAI/bge-m3`) | D2 | Accepted, to be confirmed by the Phase 2 benchmark |
| [0005](0005-vector-store-chroma-faiss-benchmark.md) | Chroma in the app, FAISS as a benchmark | D3 | Accepted |
| [0006](0006-two-audience-profiles.md) | One assistant, two audience profiles (client and staff) | D6 | Accepted |
| [0007](0007-generic-core-and-domain-packs.md) | A domain-agnostic RAG core, with tax law as the first domain pack | D7 | Accepted |
| [0008](0008-import-sources-to-markdown.md) | Official sources are imported into Markdown, not parsed at index time | Phase 1 | Accepted |
| [0009](0009-drop-box-and-consolidated-guidance.md) | A drop-box for raw sources; amended guidance imported as a consolidated version | Phase 1 | Accepted |
| [0010](0010-sentence-numbers-in-the-corpus.md) | Sentence numbers are written into the corpus as superscripts | Phase 1 | Accepted |
| [0011](0011-section-links.md) | A citation links to its section: anchor, text fragment or PDF page | Phase 1 | Accepted |
| [0012](0012-vectors-computed-elsewhere-and-committed.md) | Vectors are computed on a separate machine and committed | Phase 2 | Accepted |
| [0013](0013-embedded-chroma-rebuilt-from-committed-vectors.md) | Chroma runs embedded and is rebuilt from the committed vectors | Phase 2 | Accepted |
| [0014](0014-score-fusion-with-a-reference-rule.md) | BM25 and dense retrieval are fused by score, and a cited paragraph comes first | Phase 2, D4 | Accepted; `header` vectors with the reranker (0015) |
| [0015](0015-average-the-reranker-with-the-fused-score.md) | A local reranker reads the best 30 passages, and its score is averaged with the fused one | Phase 2 | Accepted |
| [0016](0016-questions-are-not-rewritten.md) | Questions are not rewritten before the search | Phase 2 | Accepted |
| [0017](0017-references-are-not-followed-after-the-search.md) | References between passages are not followed after the search | Phase 2 | Accepted |
| [0018](0018-the-search-stays-on-sections.md) | The search stays on sections; searching windows and citing sections is not kept | Phase 2 | Accepted |
| [0019](0019-aliases-stay.md) | Hand-written aliases stay: dense retrieval and the reranker do only part of their work | Phase 2 | Accepted |
| [0020](0020-models-served-behind-a-tunnel.md) | The service reaches its models through an SSH tunnel, and answers without them | Phase 3 | Accepted |
| [0021](0021-the-profile-comes-from-a-key.md) | Until there is a login, a key makes a caller staff | Phase 3 | Accepted |
| [0022](0022-answers-are-claims-with-sources.md) | An answer is a list of claims with their sources, written by Qwen 3.5 9B | Phase 3 | Accepted |
| [0023](0023-the-page-asks-the-service.md) | The page asks the service, and falls back to its own search | Phase 3 | Accepted |

New record: copy the structure of an existing one, take the next number, add a row here.
