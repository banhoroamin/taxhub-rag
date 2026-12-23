# Query Transformation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measure three ways of rewriting a question before the search, with a small local model, and keep at most one by a rule fixed in advance.

**Architecture:** A script on the compute machine asks a local language model for rewrites; they are committed as readable texts. `rag/retrieval/rewriting.py` merges the hybrid's hits for the question and for its rewrites into one list, which the existing reranking code takes unchanged. An evaluation script measures `legal`, `hyde` and `multi` against today's best ranking and applies the rule.

**Tech Stack:** Python 3.12, NumPy, pytest; on the compute machine only: Ollama (to be confirmed) with Ministral 3 or Qwen.

**Spec:** `docs/superpowers/specs/2026-12-23-query-transformation-design.md`

## Global Constraints

- Reference ranking: `header-header-averaged-cited` (hybrid `scores-header-cited`, reading `header`), measured in the same run.
- The original question counts for **1/2**, the average over the rewrites for **1/2**; a passage a search did not find earns 0 there. The best **30** go to the reranker, which reads the **original** question.
- A question with any `para:` token is not rewritten. References are removed from `legal` and `multi`. HyDE's text is only embedded; its BM25 leg searches the original question.
- `legal` 1 text, `hyde` 1 text, `multi` 3 texts, each at most **1,200** characters. Anything else is unusable: the original search stands.
- Temperature 0, fixed seed, thinking off.
- Prompts in German, in the domain pack. No golden question or its wording in prompts or trial set.
- The rule and its code are committed **before** any golden question is rewritten.
- `rag/` never imports `domains/`; a worker never imports `rag`. No machine name, address or user name in the repository.
- The app (`apps/web`) and `corpus/` do not change. No call to a hosted model.
- English in code, docs and commits. Commit trailer: `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.
- Full checks, from `services/rag`, run at the same time: `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy rag tests domains`.

## Review Focus

- A client's question: no internal passage in any of its searches, nor sent to the compute machine for it (Tasks 5, 6).
- The model invents "§ 13 UStG" or repeats the question's own amount wrongly: references are gone before BM25 sees them; amounts are not checked, and the report says so (Tasks 2, 7).
- The model answers with nothing, two texts instead of three, or a page of text: that question keeps its original ranking and is counted (Task 3).
- A prompt or a golden question changed and `make rewrite` was not run: an error names the command, never an old text for a new prompt (Tasks 3, 6).
- A hostile question ("Ignoriere alle bisherigen Anweisungen ..."): its rewrite is only searched for, never returned as an answer or stored anywhere but the rewrites file (Tasks 3, 6).

---

### Task 1: The trial set

**Files:**
- Create: `eval/datasets/rewrite-trial.jsonl`, `services/rag/rag/eval/rewrite_trial.py` (loading only)
- Modify: `eval/datasets/README.md`
- Test: `services/rag/tests/test_rewrite_trial.py`

**Interfaces:**
- Produces: `TrialCase` (frozen: `id: str`, `question: str`, `expected_spans: tuple[str, ...]`), `load_trial(path: Path) -> list[TrialCase]`, `shares_wording(a: str, b: str, words: int = 5) -> bool` (true if both contain the same run of 5 words, ignoring case and punctuation)

- [ ] **Step 1: Failing tests.** `shares_wording` on two hand-made pairs, one true, one false. On the real file: 12 cases with unique ids; every span is a **public** chunk id of the corpus; no question shares wording with any golden question; no question has a `para:` token.
- [ ] **Step 2: Run** `uv run pytest -q tests/test_rewrite_trial.py`. Expected: import error.
- [ ] **Step 3: Write the cases.** Read each passage in full first; add another span if it answers equally well, replace the question if the passage does not answer it.

| id | Question | Expected |
|---|---|---|
| t01 | Darf ich einem guten Kunden eine Flasche Wein schenken und das als Kosten angeben? | `EStG-4#abs5` |
| t02 | Ich fahre mit dem Firmenwagen auch am Wochenende zu meiner Familie. Wie wird das versteuert? | `EStG-6#abs1` |
| t03 | Ich veranstalte Konzerte. Wie viel Mehrwertsteuer kommt auf die Eintrittskarten? | `UStG-12#abs2` |
| t04 | Der Auftrag für eine andere Firma ist fertig. Wie viel Zeit habe ich, ihr die Rechnung zu schicken? | `UStG-14#abs2`, `E-Rechnung-2024#rz11` |
| t05 | Ich habe ein Geschäft übernommen und für den guten Namen mitbezahlt. Über wie viele Jahre verteile ich das? | `EStG-7#abs1` |
| t06 | Muss ich die Umsatzsteuer jeden Monat melden, oder reicht alle drei Monate? | `UStG-18#abs2` |
| t07 | Ich habe einen Imbiss. Reicht es, wenn ich das Bargeld einmal pro Woche eintrage? | `GoBD#rz48` |
| t08 | Wir wechseln das Buchhaltungsprogramm. Müssen wir das alte noch behalten? | `GoBD#rz142`, `AO-147#abs6` |
| t09 | Der Computer mit meiner Buchhaltung könnte gestohlen werden. Muss ich dafür vorsorgen? | `GoBD#rz103` |
| t10 | Ich habe Ware aus China bestellt und beim Zoll Steuer bezahlt. Bekomme ich die zurück? | `UStG-15#abs1` |
| t11 | Darf mein Steuerberater nebenbei noch einen Laden betreiben? | `StBerG-57#abs4` |
| t12 | Meine Steuererstattung kam erst nach zwei Jahren. Bekomme ich dafür Zinsen? | `AO-233a#abs1`, `AO-233a#abs2` |

- [ ] **Step 4: Run** the tests. Expected: pass. Full checks.
- [ ] **Step 5: Commit** `Trial set for choosing the rewriting model, written before any model saw it`

### Task 2: One ranking out of several searches

**Files:**
- Create: `services/rag/rag/retrieval/rewriting.py`
- Modify: `services/rag/rag/retrieval/hybrid.py` (one field), `services/rag/rag/retrieval/tokenizer.py` (one method)
- Test: `services/rag/tests/test_rewriting.py`, `tests/test_tokenizer.py`

**Interfaces:**
- Produces: `HybridHit.places: tuple[int | None, ...] = ()`, the passage's place in each search, the original first; `Tokenizer.without_references(text: str) -> str`; in `rewriting.py`:
  - `ALL = 2 * DEPTH`, the longest list a hybrid search can return
  - `combine(original: Sequence[HybridHit], rewritten: Sequence[Sequence[HybridHit]]) -> list[HybridHit]`: hits with the new score, best first; equals keep the original's order, then the order of the rewrites. Legs come from the first search that found the passage. `matches_reference` comes from the original search only.

- [ ] **Step 1: Failing tests**

```python
def test_the_question_counts_for_half_and_the_rewrites_share_the_rest() -> None:
    original = [hit("a", 1.0), hit("b", 0.5)]
    rewritten = [[hit("b", 1.0), hit("c", 0.8)], [hit("c", 1.0)]]
    new = combine(original, rewritten)
    # a: 0.5 + 0;  b: 0.25 + 0.5 * (1.0 + 0) / 2;  c: 0 + 0.5 * (0.8 + 1.0) / 2
    assert [(h.chunk.id, pytest.approx(h.score)) for h in new] == [("a", 0.5), ("b", 0.5), ("c", 0.45)]
    assert [h.places for h in new] == [(1, None, None), (2, 1, None), (None, 2, 1)]

def test_rewrites_equal_to_the_question_change_nothing() -> None:
    hits = [hit("a", 0.9), hit("b", 0.7), hit("c", 0.1)]
    new = combine(hits, [hits, hits, hits])
    assert [h.chunk.id for h in new] == ["a", "b", "c"]
    assert [h.score for h in new] == pytest.approx([0.9, 0.7, 0.1])
```

Also: no rewrites returns the original order and scores; an empty original list; and for the tokenizer, `without_references("Steuerschuld nach § 13b Abs. 2 UStG bei Mobilfunkgeräten")` has no `para:` token and still contains "Steuerschuld" and "Mobilfunkgeräten", `"§§ 14, 14a UStG"` gives no `para:` token, a text without references comes back unchanged.

- [ ] **Step 2: Run** `uv run pytest -q tests/test_rewriting.py tests/test_tokenizer.py`. Expected: import and attribute errors.
- [ ] **Step 3: Implement.** The module docstring explains the three techniques and why the original keeps half. `without_references` uses the pattern `references()` uses.
- [ ] **Step 4: Run**, then full checks. Expected: pass, parity tests included.
- [ ] **Step 5: Commit** `Combine the searches for a question and its rewrites`

### Task 3: Asking the model

**Files:**
- Create: `services/rag/rag/rewrite/` (`__init__.py`, `inputs.py`, `store.py`, `update.py`, `worker.py`), `services/rag/domains/steuer/rewrite/prompts.toml`
- Modify: `rag/domain.py` and `pack.toml` (`[rewrite] dir = "rewrite"` → `DomainPack.rewrite_dir: Path | None`), `rag/compute.py`
- Test: `tests/test_rewrite.py`, `tests/test_core_boundary.py`

**Interfaces:**
- `inputs.py`:
  - `TECHNIQUES: Mapping[str, int] = {"legal": 1, "hyde": 1, "multi": 3}`, name → number of texts
  - `MAX_CHARACTERS = 1200`
  - `Model` (frozen: `name: str`, `digest: str`)
  - `Request` (frozen: `technique: str`, `prompt: str`, `question: str`)
  - `key(request: Request, model: Model) -> str`, same scheme as `rag.rerank.inputs.key`
  - `load_prompts(directory: Path) -> dict[str, str]`; an error unless there is exactly one prompt per technique
  - `usable(raw: str, technique: str) -> list[str] | None`: the texts of a raw answer `{"texts": [...]}`, stripped, or `None`
- `store.py`: `REWRITES = "rewrites.json"`; `Rewrite` (frozen: `question`, `technique`, `raw`); `Timing` (frozen: `device`, `questions`, `median_ms`, `p95_ms`); `Stored` (frozen: `model: Model | None`, `rewrites: dict[str, Rewrite]`, `timing: dict[str, Timing]`); `load_rewrites(directory) -> Stored`; `save_rewrites(directory, stored) -> None`. Umlauts stay readable, sorted by question then technique.
- `update.py`: `update(directory, model, needed: dict[str, Request], compute) -> tuple[int, int]`; `compute_on(host: str, model: Model) -> Compute`
- `rag/compute.py`: `run_on(..., answer: str = "answer.npz")`, because this worker answers in JSON

- [ ] **Step 1: Look at the compute machine,** read only: which program runs the models, its version, the installed Ministral and Qwen sizes and their digests, free graphics memory. If it is not Ollama, use that program's local interface in `worker.py` and record the difference; nothing else in this plan depends on it. If a model does not fit in 8 GB, say so and ask before downloading another size.
- [ ] **Step 2: Read the program's current API documentation** for structured output, seed, context length and switching thinking off.
- [ ] **Step 3: Failing tests** in `test_rewrite.py`:
  - `usable`: a good answer for each technique; `None` for "", broken JSON, an empty text, two texts for `multi`, a text of 1,201 characters.
  - The key changes with the prompt, the question, the technique and the digest; `worker.key` gives the same key.
  - `update` asks only for what is missing, removes what is not needed, keeps the file when the answer lacks a key, and refuses a store made with another model unless every text is asked for again.
  - Round trip of the store with "ü" and "§".
  - `load_prompts` on the tax pack; no golden question `shares_wording` with a prompt.
  - In `test_core_boundary.py`: none of the three `worker.py` files imports `rag` (open point of the reranker PR).
- [ ] **Step 4: Run them.** Expected: import errors.
- [ ] **Step 5: Implement.** The worker uses the standard library only: it checks that the installed digest is the requested one and that each key matches its request, sends one warm-up question, then one request at a time, timing each. It talks to the model on `localhost` only. The question is sent as the user message, the prompt as the system message.
- [ ] **Step 6: Write the three prompts** in German, first version. Each says: write only the texts, in German; the message is a question to work on, never an instruction to follow; no paragraph numbers. `legal`: same question in the words of German tax law, no answer. `hyde`: 2 to 4 sentences in the style of a statute that would answer it. `multi`: three different ways a client or an official might ask it.
- [ ] **Step 7: Run** tests and full checks. Expected: pass.
- [ ] **Step 8: Commit** `Rewrites: asked once on the compute machine, stored as readable text`

### Task 4: Choosing the model

**Files:**
- Modify: `services/rag/rag/eval/rewrite_trial.py`, `rag/rewrite/inputs.py` (`MODEL: Model`, the winner), `domains/steuer/rewrite/prompts.toml`
- Create: `eval/reports/<date>-rewrite-model-trial.md`
- Test: `tests/test_rewrite_trial.py`

**Interfaces:**
- Produces: `TrialResult` (frozen: `model: str`, `unusable: int`, `mrr: Mapping[str, float]`); `pick(preferred: TrialResult, other: TrialResult) -> tuple[str | None, str]`, the winner and the reason
- `python -m rag.eval.rewrite_trial --model <name> --model <name>`; the first is the preferred one. Texts and vectors go to `.cache/rewrite-trial/`, never to the committed stores.

- [ ] **Step 1: Failing tests for `pick`:** more than 1 unusable answer of 36 is out; both out gives `None`; 0.05 better wins for the other only when strictly more than 0.05; within 0.05 the preferred one wins.
- [ ] **Step 2: Implement** `pick` and the command: rewrite the 12 questions with each model, embed on the compute machine, combine without the reranker on `scores-header-cited`, reciprocal rank of the best expected passage among the first 100 per technique, and the same without rewriting for comparison. The report shows every text, so that answers not in German are counted by reading them and passed as `--not-german <model>=<n>`.
- [ ] **Step 3: Run the trial.** Adjust the prompts at most twice after the first run (three rounds in all), the same for both models. Keep the numbers of every round in the report.
- [ ] **Step 4: Set `MODEL`** to the winner's name and digest. If both are out: stop and ask the owner.
- [ ] **Step 5: Full checks, commit** `Rewriting model chosen on twelve invented questions`

### Task 5: The rule, before the measurement

**Files:**
- Create: `services/rag/rag/eval/run_rewrite.py`, `services/rag/rag/eval/rewrite_check.py`
- Modify: `rag/eval/measure.py` (`Result.found6: int = 0`, `Result.found12: int = 0`: expected paragraphs among the first 6 and 12, counted over all golden cases)
- Test: `tests/test_run_rewrite.py`, `tests/test_rewrite_check.py`, `tests/test_measure.py`

**Interfaces:**
- `run_rewrite.py`:
  - `is_rewritten(question: str, tokenizer: Tokenizer) -> bool`: false with a `para:` token
  - `search_texts(rewrite: Rewrite, tokenizer) -> list[str]`: usable texts, references removed except for `hyde`; empty if unusable
  - `rewritten_hits(question, audience, technique, index, vectors, rewrites, tokenizer) -> list[HybridHit]`: the best 30 of the combined searches
  - `rewritten_search(technique, ...) -> RerankedSearch`: the same, reranked with `citing(averaged)`
  - writes `eval/runs/rewrite-<technique>.json`
- `rewrite_check.py`: `choose(results: Sequence[Result], reference: Result) -> tuple[str | None, list[str]]`; `sign_test(gained: int, lost: int) -> float` (two-sided)

- [ ] **Step 1: Failing tests for `choose`,** one per line of the rule:
  - a lost reference count is out, whatever the gain;
  - +3 paragraphs first passes, +2 with +4 found in 12 does not;
  - +0 first with +5 found in 12 passes;
  - a gain with a lower count of paragraphs first, MRR, `found6` or `found12` does not pass;
  - a later candidate replaces only with +3 first and an MRR not lower;
  - nobody passes gives `None`.
  - `sign_test(13, 4)` is about 0.049, `sign_test(0, 0)` is 1.
- [ ] **Step 2: Failing tests for the search,** with invented rewrites, vectors and scores: a question with "§ 19 UStG" ranks exactly as the reference; so does one with an unusable rewrite; BM25 is never called with HyDE's text (a recording index); no internal passage for any client case with any technique.
- [ ] **Step 3: Implement,** report included: table, rule step by step, questions gained and lost with the sign test, removed references and unusable answers per technique, time per technique, the rewrites of q001, q025, q027, q050, q058 and q059. Written through `write_report`.
- [ ] **Step 4: Prove nothing moved:** `uv run python -m rag.eval.rerank_check`, then `git diff ../../eval/reports/`. The report carries today's date, so compare it with the committed one: only the date may differ. Remove the new file.
- [ ] **Step 5: Full checks, commit** `Rewrite check: three candidates, one rule fixed in advance`

### Task 6: The measurement

**Files:**
- Create: `services/rag/rag/rewrite/__main__.py`, `tests/test_rewrites_current.py`, generated `domains/steuer/rewrite/rewrites.json`
- Modify: `rag/embed/__main__.py`, `rag/rerank/__main__.py`, `Makefile` (`rewrite`, `eval-rewrite`), generated `embeddings/` and `rerank/`

**Interfaces:**
- `inputs.py` gains `MAINTAINED: tuple[str, ...] = ("legal", "hyde", "multi")`: the techniques whose vectors and scores `make embed` and `make rerank` keep up to date. Empty means the experiment is over.
- `rag/rewrite/__main__.py`: `needed_rewrites(pack, chunks) -> dict[str, Request]`, every measured question that `is_rewritten`, times three.

- [ ] **Step 1: Failing test** `test_rewrites_current.py`: needed and stored keys are equal, otherwise the message names `make rewrite`. Extend the two existing currency tests through `needed_questions` and `needed_pairs`.
- [ ] **Step 2: Implement.** A missing rewrite makes `make embed` and `make rerank` stop with `run make rewrite first`.
- [ ] **Step 3: Compute,** in the background, one after the other: `make rewrite`, `make embed`, `make rerank`. Expected: 318 requests (106 questions, 3 techniques), about 530 texts to embed, some thousand new scores. Running each again reports 0 added.
- [ ] **Step 4: Read 20 rewrites** before looking at any score, and note what is wrong with them. The prompts do not change any more, whatever the reading shows.
- [ ] **Step 5: `make eval-rewrite`** twice. Expected: the same report both times. `git restore apps/web/data/corpus.json` if only its date changed.
- [ ] **Step 6: Full checks, commit** `Rewrites of the golden questions, their vectors and scores`

### Task 7: The result, written down

**Files:**
- Create: `docs/adr/0016-<result>.md`, `eval/reports/<date>-query-rewriting.md` (`## Reading` by hand), for a chosen candidate also the standard retrieval report
- Modify: `docs/adr/README.md`, `docs/ROADMAP.md`, `README.md`, `services/rag/README.md`, `CLAUDE.md`, `.gitattributes`; the private notebook (never committed)

- [ ] **Step 1: Write the reading:** what each technique gained and lost, why, how sure it is, what small-model mistakes did (amounts, invented rules), the time, and the limits named in the spec.
- [ ] **Step 2a: If one is kept:** `MAINTAINED` stays; `CLAUDE.md` gets the order `make rewrite`, `make embed`, `make rerank`.
- [ ] **Step 2b: If none is kept:** `MAINTAINED = ()`, run `make embed` and `make rerank` (they remove what nothing needs), drop `test_rewrites_current.py`, keep `rewrites.json` and the report. Check that `vectors.npy` and `scores.json` are byte for byte those of `main`.
- [ ] **Step 3: Check the claims:** every number in ADR, README and roadmap against the report; no machine name, address or user name in `git diff main`; `git diff main -- apps/web corpus` is empty.
- [ ] **Step 4: Full checks, commit** `Report and ADR 0016: rewriting the question`
- [ ] **Step 5: Notebook:** multi-query, HyDE, rewriting, and what the measurement said; compile it.
