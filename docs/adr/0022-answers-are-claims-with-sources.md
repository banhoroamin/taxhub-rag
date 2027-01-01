# 0022. An answer is a list of claims with their sources, written by Qwen 3.5 9B

- Status: Accepted
- Date: 2027-01-01
- Roadmap: Phase 3, tasks 1 and 2

## Context

The app asks a model for a text with `[ID]` in it and finds the ids with a regular expression. Nobody can say which sentence rests on
which source, so nobody can check it. The project also wants a local model first, and any provider as a setting.

## Decision

- The model fills in a form, enforced by a JSON schema: `reason`, `covered`, `claims`, each claim with its `sources`.
- The code decides what stands. A source that was not given is removed and reported, a claim without a source is removed, and no
  claim left is a refusal. `reason` is used by the evaluation only and never shown: it rests on no source.
- The schema does not list the allowed ids. Forced to choose from a list, a model that invents would name a real source, and nobody
  would notice.
- No usable answer from the model means its passages are shown and nothing is asserted. A hosted model never steps in for a local one.
- `TAXHUB_WRITER` names the provider: Ollama (the default), Anthropic, or a server that speaks OpenAI's format.
- The default model is `qwen3.5:9B` (digest `56671c2ab938`), chosen against `ministral-3:8b` (`1922accd5827`) by a rule fixed
  before the trial: 1 against 2 of 15 questions wrongly answered, 44 against 42 of 57 right
  ([trial](../../eval/reports/2027-01-01-answers-trial.md)).

## Alternatives considered

- **Free text with ids in it, as today.** Needs a parser, and a claim cannot be checked alone.
- **A list of allowed ids in the schema.** Hides inventions instead of preventing them.
- **A stricter prompt.** Refused all 15 questions, and more than a quarter of what it could have answered. Over the limit.
- **A hosted model now.** Better answers are likely. Kept for one comparison at the end of Phase 3, for cost and for § 203 StGB.

## Consequences

- On the golden set: 102 of 134 right, 4 of 36 questions to refuse answered
  ([report](../../eval/reports/2027-01-01-answers-golden.md)). Not to be shown to clients before claims are checked.
- A valid id does not mean that the passage supports the claim. That is the next step.
- The model often cites more finely than the ids allow (`UStG-19#abs3#s4`). Such a source counts as invented for now, which costs at
  least 8 right answers of 98.
- Search models and language model fill an 8 GB card. A larger model does not fit next to them.
