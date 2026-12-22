# FAISS indexes on German law: 2026-12-22

475 sections of the corpus, then passages of federal laws, some of them also in the corpus (`eval/datasets/faiss-benchmark-laws.json`), embedded with BAAI/bge-m3. 110 golden questions. Produced by `make benchmark-indexes`; the vectors are not in the repository (`services/rag/domains/steuer/benchmark_laws.py` says how to compute them).

FAISS 1.16.1. HNSW: 16 neighbours, `efConstruction` 100. IVF: about √n groups. Recall is the share of the exact top 12 or 25 that is returned, lowest to highest over the builds. Queries run one at a time on one core; building uses all of them. Size is the index in memory, vectors included.

## 475 passages

| Index | Setting | Recall@12 | Recall@25 | Median ms | p95 ms | Build s | MB |
|---|---|---|---|---:|---:|---:|---:|
| Flat | exact | 1.000 | 1.000 | 0.045 | 0.063 | 0.00 | 1.9 |
| HNSW | efSearch 50 | 0.992 to 0.995 | 0.990 to 0.993 | 0.042 | 0.048 | 0.03 | 2.0 |
| HNSW | efSearch 100 | 0.998 to 1.000 | 0.997 to 0.999 | 0.063 | 0.071 | 0.03 | 2.0 |
| HNSW | efSearch 200 | 0.999 to 1.000 | 1.000 | 0.104 | 0.115 | 0.03 | 2.0 |
| HNSW | efSearch 400 | 1.000 | 1.000 | 0.203 | 0.229 | 0.03 | 2.0 |
| IVF | nprobe 1 of 22 | 0.423 to 0.446 | 0.341 to 0.368 | 0.008 | 0.010 | 0.00 | 2.0 |
| IVF | nprobe 4 of 22 | 0.811 to 0.829 | 0.759 to 0.773 | 0.015 | 0.019 | 0.00 | 2.0 |
| IVF | nprobe 8 of 22 | 0.945 to 0.959 | 0.919 to 0.925 | 0.023 | 0.028 | 0.00 | 2.0 |
| IVF | nprobe 16 of 22 | 0.994 to 0.995 | 0.992 to 0.995 | 0.039 | 0.042 | 0.00 | 2.0 |
| IVF | nprobe 22 of 22 | 1.000 | 1.000 | 0.046 | 0.049 | 0.00 | 2.0 |

## 5,000 passages

| Index | Setting | Recall@12 | Recall@25 | Median ms | p95 ms | Build s | MB |
|---|---|---|---|---:|---:|---:|---:|
| Flat | exact | 1.000 | 1.000 | 0.462 | 0.645 | 0.00 | 20.5 |
| HNSW | efSearch 50 | 0.978 to 0.982 | 0.958 to 0.962 | 0.100 | 0.203 | 0.85 | 21.2 |
| HNSW | efSearch 100 | 0.991 to 0.995 | 0.988 to 0.990 | 0.191 | 0.355 | 0.85 | 21.2 |
| HNSW | efSearch 200 | 0.998 | 0.998 to 0.999 | 0.336 | 0.491 | 0.85 | 21.2 |
| HNSW | efSearch 400 | 0.998 | 0.999 to 1.000 | 0.649 | 0.851 | 0.85 | 21.2 |
| IVF | nprobe 1 of 71 | 0.434 to 0.477 | 0.406 to 0.427 | 0.018 | 0.024 | 0.03 | 20.8 |
| IVF | nprobe 4 of 71 | 0.755 to 0.792 | 0.727 to 0.750 | 0.039 | 0.066 | 0.03 | 20.8 |
| IVF | nprobe 8 of 71 | 0.863 to 0.877 | 0.833 to 0.851 | 0.069 | 0.100 | 0.03 | 20.8 |
| IVF | nprobe 16 of 71 | 0.944 to 0.946 | 0.925 to 0.935 | 0.130 | 0.243 | 0.03 | 20.8 |
| IVF | nprobe 32 of 71 | 0.980 to 0.986 | 0.977 to 0.983 | 0.250 | 0.547 | 0.03 | 20.8 |

## 50,000 passages

| Index | Setting | Recall@12 | Recall@25 | Median ms | p95 ms | Build s | MB |
|---|---|---|---|---:|---:|---:|---:|
| Flat | exact | 1.000 | 1.000 | 4.459 | 7.174 | 0.04 | 204.8 |
| HNSW | efSearch 50 | 0.905 to 0.920 | 0.875 to 0.884 | 0.199 | 0.316 | 9.11 | 212.0 |
| HNSW | efSearch 100 | 0.960 to 0.964 | 0.939 to 0.948 | 0.358 | 0.584 | 9.11 | 212.0 |
| HNSW | efSearch 200 | 0.983 to 0.986 | 0.976 to 0.978 | 0.691 | 0.902 | 9.11 | 212.0 |
| HNSW | efSearch 400 | 0.993 to 0.995 | 0.992 to 0.993 | 1.198 | 1.625 | 9.11 | 212.0 |
| IVF | nprobe 1 of 224 | 0.415 to 0.483 | 0.381 to 0.434 | 0.050 | 0.290 | 0.51 | 206.1 |
| IVF | nprobe 4 of 224 | 0.703 to 0.730 | 0.657 to 0.690 | 0.131 | 0.970 | 0.51 | 206.1 |
| IVF | nprobe 8 of 224 | 0.806 to 0.820 | 0.763 to 0.789 | 0.217 | 0.523 | 0.51 | 206.1 |
| IVF | nprobe 16 of 224 | 0.895 to 0.908 | 0.861 to 0.881 | 0.392 | 0.812 | 0.51 | 206.1 |
| IVF | nprobe 32 of 224 | 0.943 to 0.948 | 0.931 to 0.935 | 0.750 | 1.458 | 0.51 | 206.1 |

## Reading

- **At the size of the corpus, compare everything.** With 475 sections the exact search takes about
  0.05 ms. No setting that keeps 99% of the neighbours is clearly faster, so an index has nothing
  to give.
- **At 5,000 passages it starts to differ, in microseconds.** HNSW at `efSearch` 100 takes 0.19 ms
  instead of 0.46 and loses about 1% of the neighbours. At 400 it is slower than comparing
  everything.
- **At 50,000 an index is almost 4 to 6 times faster, at a small loss.** HNSW takes 1.20 ms at `efSearch`
  400 (at least 0.992 of the top 25) and 0.69 ms at 200 (at least 0.976), where the exact search
  takes 4.46 ms. The exact time grows with the collection, about ten times for ten times the
  passages; the HNSW time only doubles.
- **Whether it pays off is another question.** The saving at 50,000 is 3 to 4 ms, in a request that
  waits seconds for the language model. Extending the straight line, which is an estimate and not a
  measurement, the exact search would take about 45 ms at 500,000 passages and 90 ms at a million.
  That is where an index would start to be worth its misses, or earlier with many questions at once.
- **The same setting loses more as the collection grows.** At `efSearch` 100, the lowest recall of
  the top 25 goes from 0.997 to 0.988 to 0.939: at 50,000 passages, more than one passage of the 25 is
  missing on average. A setting checked on a small corpus is not checked for a larger one, which is
  why `SEARCH_EF` of the Chroma store must be measured again when the corpus grows.
- **HNSW is better than IVF here once few misses are allowed.** For the same time at 50,000 (0.69
  and 0.75 ms) HNSW finds at least 0.976 of the top 25 and IVF 0.931. IVF is built in 0.5 s instead
  of 9 s, which matters for a collection that is rebuilt all the time; ours is not. Memory does
  not separate them: the vectors are almost all of it (204.8 MB, 212.0 with the HNSW graph).
- **Verdict on ADR 0005: confirmed.** The application keeps Chroma for what it was chosen for,
  filters and persistence, not for speed. FAISS stays a development dependency.

What this does not say:

- Recall here means "the same passages as the exact search", not "the right passages". No golden
  question was scored for its answer.
- The collection contains some passages twice. Laws of the corpus (UStG, AO, EStG, ...) were
  downloaded too, and 148 of its 475 sections have a nearly identical copy among the 50,000. The
  copies fill 1.8 of the exact top 25 on average, in 72 of the 110 questions. Measured again without
  them (49,855 passages), the lowest recall of the top 25 is 0.990 instead of 0.992 at `efSearch`
  400, and 0.972 instead of 0.976 at 200: the conclusions hold, the third decimal does not.
- One laptop, one embedding model, 110 questions mostly about tax. Between two runs the recalls were
  identical and the median times differed by at most 13%, on a machine with little else to do (45%
  on one setting when other programs ran). The p95 times moved much more, up to almost four times
  for IVF, and should not be compared closely.
- No visibility filter: FAISS was searched without one, and filtering changes the behaviour of an
  approximate index.
- At 475 passages FAISS warns that it has too few of them to place the IVF groups well.
- Made-up vectors would have misled. A first probe on our vectors mixed with noise gave HNSW a
  recall of 0.74 at 50,000 passages and `efSearch` 200, where real German law gives 0.98.
