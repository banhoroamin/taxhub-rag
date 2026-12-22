# Dense retrieval: Chroma next to exact search — 2026-12-21

Chroma 1.5.9, embedded, cosine space, HNSW ef_construction=100, ef_search=400, max_neighbors=16, resize_factor=1.2, space=cosine, sync_threshold=1000. 475 sections; every golden question searched as its audience, top 25. Produced by `python -m rag.eval.chroma_check`.

## Same passages as exact search

| Variant | k | Same set | Same order | Differing cases |
|---|---:|---:|---:|---|
| text | 1 | 110/110 | 110/110 | none |
| text | 5 | 110/110 | 110/110 | none |
| text | 12 | 110/110 | 110/110 | none |
| text | 25 | 110/110 | 110/110 | none |
| header | 1 | 110/110 | 110/110 | none |
| header | 5 | 110/110 | 110/110 | none |
| header | 12 | 110/110 | 110/110 | none |
| header | 25 | 110/110 | 110/110 | none |

Largest score difference on a passage both returned: text 1.0e-06, header 1.3e-06.

## Time

One query, in milliseconds, on this machine; building the collection, in seconds.

| Variant | Exact median | Exact slowest | Chroma median | Chroma slowest | Chroma build |
|---|---:|---:|---:|---:|---:|
| text | 0.14 | 0.15 | 1.77 | 2.31 | 0.17 |
| header | 0.13 | 0.18 | 1.80 | 2.19 | 0.13 |

## Search breadth

`ef_search` is how many candidates the HNSW walk keeps; 400 is the setting used above (`rag/retrieval/chroma.py`). Each breadth is built 8 times: per build, the questions whose top 25 differs from the exact one, in passages or order.

| Variant | ef_search | Questions differing, per build | Median query (ms) |
|---|---:|---|---:|
| text | 100 | 1, 7, 1, 1, 0, 5, 3, 2 | 1.51 |
| text | 200 | 0, 0, 0, 0, 0, 0, 0, 0 | 1.63 |
| text | 400 | 0, 0, 0, 0, 0, 0, 0, 0 | 1.70 |
| header | 100 | 5, 4, 2, 5, 3, 7, 5, 4 | 1.45 |
| header | 200 | 0, 0, 1, 0, 0, 1, 0, 0 | 1.59 |
| header | 400 | 0, 0, 0, 0, 0, 0, 0, 0 | 1.69 |

## Reading

- **With `ef_search` = 400, Chroma returns what the exact search returns**: the same 25 passages
  in the same order for all 110 questions and both variants, with scores within 1.3e-6 (Chroma
  computes in 32-bit numbers). The metrics of `dense-text-chroma` are those of `dense-text` to the
  third decimal (`2026-12-21-retrieval-dense-text-chroma.md`).
- **With Chroma's default, 100, it does not**, even on 475 sections. In every run of this check,
  most builds miss at least one true neighbour of some golden question; in the first measurement a
  rank-7 passage of q019 was replaced by one ranked 26th. These are misses, not swapped ties: the
  missing passages score clearly above the ones that replace them. The header variant misses more
  often than the text variant.
- **Two builds of the same vectors are not the same index.** HNSW places each vector at a random
  level of its graph, so the counts per build change from one run of this check to the next
  (between 0 and 9 questions at 100 over all runs so far, 0 or 1 at 200, always 0 at 400). The
  table above is one run; the rule drawn from it, not the exact counts, is what holds.
- **Nothing is gained in speed at this size.** The exact search takes about 0.14 ms per question,
  Chroma about 1.8 ms: comparing a question with 475 vectors is cheaper than walking a graph and
  passing through Chroma's database layer. Raising `ef_search` from 100 to 400 costs about 0.2 ms.
  ADR 0005 predicted "no practical difference"; the measured difference is in the other direction,
  and too small to matter for a request that waits seconds for the language model.
- **What this does not measure**: a corpus of millions of passages, where an approximate search
  pays off and 400 would no longer visit nearly everything; Chroma as a server (Phase 6). The
  FAISS benchmark (Phase 2, task 3) measures recall against speed for several index types.
