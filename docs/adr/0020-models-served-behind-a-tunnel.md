# 0020. The service reaches its models through a tunnel, and answers without them

- Status: Accepted
- Date: 2027-01-01
- Roadmap: Phase 3 (the Python service of ADR 0002)

## Context

Vectors and reranker scores were computed in batches: copy a script, load the model, compute, end (ADR 0012).
A live question cannot wait for that; opening the SSH connection alone takes 5 seconds. ADR 0012 left open how live
questions travel, since they are client data, and what happens when the compute machine is off, which is often.

## Decision

- **A small model server** (`rag/models/server.py`) keeps bge-m3 and the reranker loaded. Like the workers it is one script
  that needs no copy of the repository. One question at a time uses the card.
- **It is reached through an SSH tunnel** (`make models`). It listens on its own machine only, so nothing is opened to the
  network and questions travel encrypted. It stops when the connection does. Another address must use `https`.
- **The search knows two interfaces**, `Embedder` and `Reranker`. Where a model runs is a setting. Each answer names the
  model and its exact version; any other one counts as down, because vectors of two models do not compare.
- **Three modes, always named in the answer:** `full`; `hybrid` without the reranker; `bm25` without a vector or a vector
  store. A model that fails is left alone for 30 seconds, so a machine that is off slows one question and not all.
- **The text of a question is never logged,** neither here nor by the model server.
- The language model of the next step follows the same idea: an interface with one adapter per kind of provider, local by
  default. A hosted one needs its name *and* its key, and never replaces a local one that fails: that would send a client's
  question out of the house without anybody deciding it.

## Alternatives considered

- **Everything on the compute machine.** One program, but no answer at all when it is off.
- **Everything on the laptop.** Its 8 GB of memory are too few.
- **A port open on the local network, with a key.** No tunnel to keep open, but questions would cross the network in clear
  text, or the server would need certificates.
- **FastAPI for the model server too.** Nicer code, more to install over there. Three addresses need only the standard library.

## Consequences

- Two programs to start, `make models` and `make service`. The second works without the first.
- Passages are read in groups of similar length, so that a very long one does not stretch seven short ones. The slow
  questions became a third faster. Scores change slightly (by 0.016 at most), and two passages that are all but equal can swap
  places ([report](../../eval/reports/2027-01-01-service.md)).
- The same card also runs the language model. All three fit, with little room left.
- One service for one machine. Several at once, a queue, or a server that is not ours need another decision (Phase 6).
