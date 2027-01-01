# The Python service: live search, and models that can be swapped

- Date: 2027-01-01
- Roadmap: Phase 3, step 2 of 7 (the service); the contract for step 3 (the answering model)
- ADRs: 0002 (Python core behind FastAPI), 0004 (local models first), 0006 (two profiles), 0007 (core and
  domain pack), 0012 (compute machine), 0013 to 0015 (the ranking). New ones record where the models run
  and how a caller's profile is known.
- Status: approved by the owner on 2027-01-01

## Intent

The search of Phase 2 only runs on questions whose vectors and scores were computed beforehand. A live
question needs both models at once. Opening an SSH connection alone takes 5.3 seconds here, the search 0.3:
the models have to stay loaded and the connection open.

The owner wants something generic: the same service with a hosted API (Anthropic or another) or with a
local model, by configuration. During development everything runs on the owner's own machine, with Ministral
through Ollama, so that building costs nothing.

## Goals

- `POST /search`: a question in, the passages of today's ranking out, each with the reason for its place.
- `GET /health`: what works and what does not.
- Every model behind an interface. Which one is used is a setting, never a change of code.
- The service keeps answering when the models or the vector store are down.
- A client never receives an internal passage, in any mode.

## Non-goals

- Writing an answer (step 3). `/search` returns passages and asserts nothing.
- Changing the web app (step 4), logging users in (Phase 4), deploying (Phase 6).
- Several questions at once at full speed: there is one graphics card.

## Models that can be swapped

| Role | During development | Later | What a swap costs |
|---|---|---|---|
| Vector of the question | bge-m3, compute machine | another server with the same model | another *model* means new vectors for the whole corpus, and a retrieval report |
| Reranker | bge-reranker-v2-m3, compute machine | the same | new scores and a retrieval report |
| Answer (step 3) | Ministral 3 8B, Ollama | Anthropic, or any OpenAI-compatible server | a setting, and a generation report |

- The core knows three small interfaces: `embed(question)`, `score(question, texts)` and, from step 3,
  `complete(system, question, schema)`, which returns data that fits the schema, or an error.
- Step 3 builds three adapters for the last one: **Ollama** (its own API, because the size of the context must be
  set), **Anthropic**, and **OpenAI-compatible**, a format many hosted and local servers speak. Differences stay
  in the adapter: how a schema is asked for, how thinking is switched off, how tokens are counted.
- The same checks run on whatever comes back: schema, citations, refusal. No guarantee depends on a provider.
- **Local is the default.** A hosted provider needs its name *and* its key in the settings. A key alone switches
  nothing on, and a local model that fails is never replaced by a hosted one: that would send a client's question
  out of the house, and cost money, without anybody deciding it (rule 6).
- Every answer names the model that wrote it.
- Tests use fake models. Nothing in the tests or in CI calls a paid API.

## Approaches: where the models run

- **A. Service on the laptop, model server on the compute machine.** Two programs, one connection to look after.
  With the compute machine off, BM25 still answers.
- **B. Everything on the compute machine.** One program, no network between search and models. Off means no
  answer at all, and the code would be developed on one machine and run on another.
- **C. Everything on the laptop.** 8 GB of memory are too few (ADR 0012).

Proposed: A. It is also the shape of a deployment: a small service, and models where the graphics card is.

## Design

**Model server** (`rag/models/server.py`). One script that runs alone, like the workers, with its dependencies in its
header. It loads both models once, at the revisions of ADR 0004 and 0015, and answers `/embed`, `/score` and
`/health`. It listens on `127.0.0.1` only. Texts over the model's limit are an error, never cut. One request at a
time uses the card.

**Connection.** `make models` copies the script, starts it and holds an SSH tunnel that carries the model server
and Ollama. Nothing is opened to the network, and questions travel encrypted. Stopping the command stops the server it
started. The host comes from `TAXHUB_COMPUTE_HOST`; no machine name is in the code.

**Service** (`rag/api/`). FastAPI. Chunks, BM25 and Chroma are loaded at start. The ranking is the one in use,
`header-header-averaged-cited`, from the existing modules.

**Who is asking** (ADR 0006). `Authorization: Bearer <key>` is compared with the staff key of the settings.

| Request | Profile |
|---|---|
| no key | client |
| the staff key | staff |
| any other key | refused (401) |
| no staff key configured | nobody can be staff |

A profile in the body or the question changes nothing; an unknown field in the body is refused.

**When something is down:**

| Down | Mode | Order |
|---|---|---|
| nothing | `full` | hybrid and reranker |
| reranker | `hybrid` | BM25 and vectors |
| vector of the question, or Chroma | `bm25` | BM25 alone |

Every answer carries its mode. Each call to a model has a timeout. After a failure the service leaves that model
alone for 30 seconds, so a machine that is off slows one question, not every one. A failure is never an empty 500.

**Logs** hold the mode, the times and the ids of passages, never the text of a question.

**Settings** come from the environment, checked at start, with an error that names the wrong one. Keys are never
printed.

## How we know it works

Fixed before measuring:

1. All 134 golden questions through the live service, in `full` mode, against the committed ranking. The first
   6 passages must be the same, in the same order, for every question. Live vectors can differ from stored ones in
   the last digits, so any difference is listed with its scores and explained, not waved through.
2. Time per question as the caller sees it, network included: median and 95th percentile.
3. The model server is stopped during a run: `/search` answers in `bm25` mode, and returns to `full` by itself once
   the server is back.
4. No internal passage for a client, in all three modes, on every golden question.
5. Memory of the graphics card with both models loaded, then with Ministral too. Ministral alone took 6.3 GB of 8 on
   2027-01-01 and already ran 8% on the processor, so all three will probably not fit. Step 3 then chooses between a
   smaller model, a shorter context and loading in turn.

The report goes to `eval/reports/`. 1 to 4 decide whether the step is done; 5 is information for step 3.

## Left to the builder

File layout inside `rag/models/` and `rag/api/`, the exact timeouts (from the measured times), names of settings.
