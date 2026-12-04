# 0006. One assistant, two audience profiles (client and staff)

- Status: Accepted
- Date: 2026-12-03
- Roadmap: Phases 1–5 (cross-cutting)

## Context

The project addressed two audiences without saying so. The demo script is written from the
client's side ("Ich habe letztes Jahr 20.000 Euro Umsatz gemacht…"), while the Phase 4 goal in the
roadmap was "a multi-turn assistant for Kanzlei staff".

The independent review of the golden set made the gap concrete. q046 ("Wir haben eine Frist
verpasst. Was passiert jetzt intern?") is answered by `KANZLEI-FRIST-01#2.5`, an internal procedure
that itself forbids staff from telling the client about a missed deadline without the
Berufsträger's approval. The right answer for a staff member is the procedure; the right answer for
a client is an escalation that reveals none of it. One question, two correct behaviours.

The firm handbook is mixed. Fees and the documents a new client must bring are client-facing;
triage rules, internal deadlines and the missed-deadline procedure are not. Statutes are public.

## Decision

One retrieval and generation pipeline, one model, two **profiles**: `client` and `staff`. A profile
changes what the model may see, how it is instructed and what it may do. It never changes the
grounding rules.

1. **Corpus.** Every passage has a `visibility`: `public` or `internal`. Statutes and authority
   guidance are `public`. Firm documents are marked per section, because a single document mixes
   both. Firm documents are `internal` unless marked otherwise (fail closed): a forgotten label hides
   a passage from clients instead of leaking it. Ingestion rejects a firm document whose sections
   cannot be resolved to a visibility.
2. **Retrieval.** The visibility filter is applied *before* ranking, in every leg (BM25, dense,
   graph expansion). A passage the profile may not see never reaches the reranker or the model, so it
   cannot be quoted, paraphrased or cited. Filtering after ranking is not acceptable: it leaks
   through the prompt.
3. **Citation validation.** The server validates citations against the candidates the profile was
   allowed to retrieve. An internal citation in a client answer is stripped and surfaced, like an
   invented one.
4. **Generation.** Two system prompts. `client`: plain German, no internal procedure, escalation by
   default, no binding advice. `staff`: may cite internal procedure and use technical vocabulary.
   Rule 1 (answer only from retrieved sources) and rule 2 (refuse and escalate when not covered) are
   identical for both.
5. **Authentication.** The profile comes from the authenticated session, server-side. It is never
   read from the request body or inferred from the question; otherwise "Ich bin Mitarbeiter" in the
   chat would unlock internal documents. The public demo may offer a visible profile switch,
   labelled as a demo feature.
6. **Evaluation.** Each golden case gets an `audience` field. Metrics are reported per audience.
   A new case type, `leak`, asks for internal content from the client profile and passes only if no
   internal passage is retrieved or cited.

## Alternatives considered

- **Two fine-tuned models.** Weeks of work, thousands of labelled examples we do not have, and
  answers that come from weights instead of cited text, which contradicts rule 1. RAG does not train
  the generator; nothing here needs training.
- **One profile, clients only.** Simpler, but throws away the staff use case the roadmap already
  targets, and q046-type questions would have no correct answer.
- **Filter after retrieval, or tell the model not to use internal passages.** A prompt is not an
  access control. Anything in the context window can leak.
- **Two separate indexes.** Works, but duplicates every statute and doubles ingestion. A metadata
  filter on one index does the same job; Chroma supports it, and the same mechanism later isolates
  firms from each other (the multi-tenant stretch goal).

## Consequences

- About 4–6 extra days, spread over Phases 1–5 instead of a separate phase.
- Every firm document needs section-level visibility labels, and every golden case an `audience`.
  Cheaper before the Phase 2 index exists than after.
- About 20 staff cases and 10 leak cases to write and review by hand.
- The trace for every answer shows the active profile and which passages the filter removed, so a
  missing source can be told apart from a hidden one.
- Demo gains a fourth step: the same question asked as client and as staff.
