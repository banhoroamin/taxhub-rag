# Written answers: claims with their sources, and a model that is a setting

- Date: 2027-01-01
- Roadmap: Phase 3, step 3 of 7
- ADRs: 0004 (local models first), 0006 (two profiles), 0007 (core and domain pack), 0020 (the service and its models).
  A new one records the form of an answer and the model chosen.
- Status: approved by the owner on 2027-01-01, with form A

## Intent

The service finds passages. Now a language model writes the answer from them, and the code checks what it can check
without judging language. The model is a setting: local during development, so that building costs nothing.

## Goals

- `POST /answer`: a question in; an answer out, as a list of claims, each with the passages it rests on. Or a refusal.
- No regex on what the model writes (exit criterion of Phase 3).
- Three adapters: Ollama (default), Anthropic, OpenAI-compatible.
- A measure of answers that can be repeated, and a local model chosen by it.

## Non-goals

- Judging whether a passage really supports a claim (step 5). Two prompts for two profiles, and "partly covered"
  (step 6). Streaming, caching, comparing with a paid model (step 7).
- The web app, and sorting a request by subject and urgency (step 4, when the page needs it).

## Approaches: the form of an answer

- **A. A list of claims,** each with its sources, as JSON that a schema forces. Read directly; step 5 gets its claims ready
  made. The style is a little drier.
- **B. Free text with `[ID]` inside,** as the app does today. Reads more naturally; the ids have to be found by a pattern, and
  step 5 has to cut the text into claims first.

Chosen by the owner: **A**.

## Design

**What the model fills in:** `reason` (one sentence, first, so that it thinks before it decides), `covered` (yes or no), `claims`
(each `text` and `sources`).

**Sources are not limited by the schema.** It could list the allowed ids, and then no invented one could be written. But the
model would be forced to pick a real one instead, and a wrong citation that exists is harder to see than one that does
not. So an invented id stays possible, is removed here, and is reported.

**What the code decides,** whatever the model and whoever asks:

| The model's draft | Result |
|---|---|
| a source that was not among the passages it got | removed from the claim, listed in `invented` |
| a claim without any valid source | removed, counted in `removed` |
| not covered, or no claim left | `refused` |
| no passage found at all | `refused`, the model is not asked |
| model down, too slow, or an answer that does not fit the schema | `passages`: what was found, nothing asserted |

The `reason` is never returned to the caller. In a first try Ministral explained a refusal with a law that was not in its
passages: that sentence is model knowledge without a source.

**Too much text.** By default Ollama cuts the start of a text that is too long and answers anyway (tried on 2027-01-01). The adapter
asks it to refuse instead. The last passage is then left out and the model asked again; `left_out` names what it did not
read.

**Adapters** (`rag/models/writer.py`) share one method, `complete(system, question, schema)`. An answer that stopped early
counts as none. Anthropic goes through its own library. Each answer names its model.

**Settings:** `TAXHUB_WRITER` (`ollama`, `anthropic`, `openai`), `TAXHUB_WRITER_MODEL`, `TAXHUB_WRITER_URL`,
`TAXHUB_WRITER_KEY`. Hosted ones need their name, model and key; an address elsewhere needs `https`. Nothing replaces a model
that fails by another one.

**Prompt:** a file of the domain pack (`domains/steuer/prompts/answer.md`), named in `pack.toml`.

**The question is never logged,** nor the answer: it repeats the question.

## Measuring

Checked by code alone, per question:

1. **Decision:** answered or refused, as expected.
2. **Citation:** at least one expected paragraph is cited, and how many of all expected ones.
3. **Numbers expected:** numbers of the key facts that are in the answer ("fünf" counts as 5).
4. **Numbers without a source:** a number in a claim that is neither in the passages it cites nor in the question.

An answer counts as *right* when the decision is as expected, an expected paragraph is cited and no number is without a source.
This does not say that the sentences are true: step 5 does.

**Trial.** The 30 fresh and 12 linked questions, and 15 new ones to refuse (`eval/datasets/answer-trial.jsonl`), reviewed by the
owner before any model sees them. Prompts are changed on these only.

**Choosing between Ministral 3 8B and Qwen 3.5 9B,** fixed before the trial, with the same prompt for both:

1. A model that refuses more than a quarter of the questions it should answer, although an expected paragraph was among its
   passages, is out.
2. Then the one that answers fewer of the questions to refuse.
3. If equal, the one with more right answers; if equal, the faster one.

**Result.** The chosen model answers the 134 golden questions once. Passages are found first, with the models of the search, and
written about afterwards, so that the language model has the card for itself. Every miss on a question to refuse is
listed.

## Left to the builder

Names and files, timeouts, the size of the context, the wording of the prompt.
