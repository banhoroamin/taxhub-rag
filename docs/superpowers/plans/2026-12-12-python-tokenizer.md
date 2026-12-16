# Python Tokenizer Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Port `apps/web/lib/german.ts` to Python so that both produce identical tokens, with the
German/tax vocabulary in the domain pack.

**Architecture:** The TypeScript tokenizer keeps its behaviour but exposes its vocabulary as named
constants; a script exports those constants and the tokens of every indexed text to a committed
fixture. The Python core reads the vocabulary from `pack.toml` (`[tokenizer]`), implements the
same algorithm, and a parity test compares lists and tokens exactly.

**Tech Stack:** TypeScript (esbuild + node scripts, as the existing `test:german`), Python 3.12,
uv, pytest, ruff, mypy strict.

**Spec:** `docs/superpowers/specs/2026-12-12-python-tokenizer-design.md`

## Global Constraints

- No retrieval behaviour changes. `eval/runs/bm25-ts.json` produced by `npm run eval:export` must
  be byte-identical before and after the TypeScript changes.
- Core code under `services/rag/rag/` never imports `domains/` and contains no German or tax
  vocabulary (ADR 0007; `tests/test_core_boundary.py`).
- Parity is exact: same tokens, same order, for every fixture text. No tolerance.
- Code, docs and commit messages in English. Commit messages end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Python passes `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy rag tests`.
- A defect found in a tokenizer rule is reported to the owner, not fixed in this PR.

## Review Focus

1. **Unicode case folding:** Python `re.IGNORECASE` without `re.ASCII` lets `[a-z]` match "K"
   (Kelvin sign) and "ſ"; JavaScript without the `u` flag does not. Expected: same tokens as TS.
   → Python patterns use `re.ASCII`, and whitespace is an explicit class equal to JavaScript's
   `\s` (`JS_SPACE`); edge text in Task 1's `EXTRA` list, checked in Task 3.
2. **No-break spaces** (` `, ` `) in "25 000 Euro" and "§ 19 UStG":
   JavaScript's `\s` matches them, so `re.ASCII`'s `\s` would not. → `EXTRA` list.
3. **Non-ASCII digits:** Python `\d` matches "٣" and `str.isdigit()` is true for "¹". Expected:
   neither is a digit (TS `\d` is ASCII). → digits are `[0-9]` everywhere; `EXTRA` list.
4. **A blocked amount followed by a real one:** "nach Absatz 2 200 000 Euro" → the matcher must
   retry from the next character, giving "absatz 2 200000". → pytest case in Task 3.
5. **Empty and separator-only input** ("", "   ", "§", "¹²³") → `[]` with no exception. →
   `EXTRA` list and a pytest case.

---

### Task 1: TypeScript vocabulary as data, and the token fixture

**Files:**
- Modify: `apps/web/lib/german.ts`
- Modify: `apps/web/scripts/pfade.ts` (add `TOKENS_FIXTURE`)
- Create: `apps/web/scripts/export-tokens.ts`
- Modify: `apps/web/package.json` (script `export:tokens`, same esbuild pattern as `test:german`)
- Modify: `.github/workflows/ci.yml` (web job)
- Create: `services/rag/tests/fixtures/tokens-ts.json` (generated)

**Interfaces:**
- Produces (exported from `german.ts`): `FALTUNG: [string, string][]`
  (`[["ä","ae"],["ö","oe"],["ü","ue"],["ß","ss"]]`), `STOPWORTER_LISTE: string[]`,
  `SUFFIX_STUFEN: { laengerAls: number; endungen: string[] }[]`, `BAUSTEINE: string[]`,
  `FUGEN: string[]` (`["es","en","s","n"]`), `GESETZE: string[]`
  (`["estg","ustg","ao","hgb","gewstg","kstg"]`), `BEZUGSWOERTER: string[]`
  (`["absatz","abs.","satz","nummer","nr.","buchstabe"]`).
- Produces (fixture `services/rag/tests/fixtures/tokens-ts.json`):
  `{"vocabulary": {"folding": [[from,to],...], "stopwords": [...], "suffixes":
  [{"longer_than": n, "endings": [...]}, ...], "compounds": [...], "linking_morphemes": [...],
  "law_abbreviations": [...], "amount_blockers": [...]}, "texts": [{"source": str, "text": str,
  "tokens": str}]}` where `tokens` is the token list joined by single spaces.

- [ ] **Step 1: Record the baseline rankings**

Run: `npm --prefix apps/web run -s ingest && npm --prefix apps/web run -s eval:export && cp eval/runs/bm25-ts.json "$TMPDIR/bm25-before.json"`
Expected: file copied.

- [ ] **Step 2: Turn the vocabulary into exported constants**

`stamm`, `zerlegen`, `paragraphen` and the `BETRAG` regex are rebuilt from the constants above,
keeping their exact semantics: each stemming step is `new RegExp("(" + endungen.join("|") + ")$")`
applied once with `.replace` in list order; `GESETZE` and `BEZUGSWOERTER` are escaped and joined
into the same alternations as today. Remove the duplicate `"rechnung"` from `BAUSTEINE`
(behaviour-neutral: it is a lookup list). Header comment: the lists are mirrored in
`services/rag/domains/steuer/pack.toml` (`[tokenizer]`), the parity test fails if they drift.

- [ ] **Step 3: Prove nothing moved**

Run: `npm --prefix apps/web run -s test:german && npm --prefix apps/web run -s test:retrieval && npm --prefix apps/web run -s eval:export && cmp eval/runs/bm25-ts.json "$TMPDIR/bm25-before.json"`
Expected: `5/5 bestanden.`, retrieval test passes, `cmp` prints nothing.

- [ ] **Step 4: Write `export-tokens.ts`**

Inputs, in this order, each with a `source` label:
- every golden question (`golden:q001`),
- for every chunk of `corpus.json`, the three strings BM25 tokenises (see `lib/bm25.ts`):
  `chunk:<id>:text` = `chunk.text`, `chunk:<id>:title` =
  `` `${chunk.titel} ${chunk.fundstelle} ${chunk.werk}` ``, `chunk:<id>:aliases` =
  `chunk.aliase.join(" ")`,
- an `EXTRA` list (`extra:<n>`): every string used in `scripts/test-german.ts`, plus
  `"25 000 Euro"`, `"25 000 Euro"`, `"§ 19 UStG"`, `"§§ 13b Abs. 2 ustg"`,
  `"Kleinunternehmer"`, `"ſteuer"`, `"§ ٣ UStG"`, `"¹²³"`, `""`, `"   "`, `"§"`,
  `"Umsatzsteuervoranmeldungsfrist"`, `"Absatz 2 200 000 Euro und 30 000 Euro"`.

Writes the fixture with one `texts` entry per line (stable, readable diffs) to
`TOKENS_FIXTURE = join(REPO_ROOT, "services", "rag", "tests", "fixtures", "tokens-ts.json")`.

- [ ] **Step 5: Generate and wire CI**

Run: `npm --prefix apps/web run -s export:tokens && wc -c services/rag/tests/fixtures/tokens-ts.json`
Expected: file exists, well under 2 MB.

In `.github/workflows/ci.yml`, web job, after `npm run test:retrieval`:
```yaml
      - run: npm run export:tokens
      - run: git diff --exit-code ../../services/rag/tests/fixtures/tokens-ts.json  # fixture is current
```

- [ ] **Step 6: Commit**

```bash
git add apps/web/lib/german.ts apps/web/scripts/pfade.ts apps/web/scripts/export-tokens.ts apps/web/package.json .github/workflows/ci.yml services/rag/tests/fixtures/tokens-ts.json
git commit -m "Tokenizer vocabulary as data, exported with its tokens for the Python port"
```

---

### Task 2: `[tokenizer]` in the pack

**Files:**
- Modify: `services/rag/rag/domain.py`
- Modify: `services/rag/domains/steuer/pack.toml`
- Create: `services/rag/tests/test_tokenizer_parity.py`

**Interfaces:**
- Consumes: the fixture's `vocabulary` (Task 1).
- Produces, in `rag/domain.py`:
  ```python
  @dataclass(frozen=True)
  class SuffixStep:
      longer_than: int
      endings: tuple[str, ...]

  @dataclass(frozen=True)
  class TokenizerRules:
      folding: tuple[tuple[str, str], ...]
      stopwords: tuple[str, ...]          # as written; the tokenizer folds them
      suffixes: tuple[SuffixStep, ...]
      compounds: tuple[str, ...]
      linking_morphemes: tuple[str, ...]
      law_abbreviations: tuple[str, ...]
      amount_blockers: tuple[str, ...]
  ```
  and `DomainPack.tokenizer: TokenizerRules | None = None`, loaded by `_tokenizer_rules(raw, path)`
  in the style of `_sentence_rules` (unknown keys → `PackError`).

- [ ] **Step 1: Write the failing test**

```python
def test_pack_vocabulary_matches_typescript() -> None:
    rules = load_pack(SERVICE / "domains" / "steuer").tokenizer
    ts = json.loads(FIXTURE.read_text(encoding="utf-8"))["vocabulary"]
    assert rules is not None
    assert [list(p) for p in rules.folding] == ts["folding"]
    assert list(rules.stopwords) == ts["stopwords"]
    assert [{"longer_than": s.longer_than, "endings": list(s.endings)} for s in rules.suffixes] == ts["suffixes"]
    assert list(rules.compounds) == ts["compounds"]
    assert list(rules.linking_morphemes) == ts["linking_morphemes"]
    assert list(rules.law_abbreviations) == ts["law_abbreviations"]
    assert list(rules.amount_blockers) == ts["amount_blockers"]

def test_unknown_tokenizer_key_is_rejected(tmp_path: Path) -> None: ...
    # copy minimal_pack, append "[tokenizer]\nstemmer = []", expect PackError matching "tokenizer"
```

- [ ] **Step 2: Run to verify it fails**

Run: `cd services/rag && uv run pytest tests/test_tokenizer_parity.py -q`
Expected: FAIL (`DomainPack` has no attribute `tokenizer`).

- [ ] **Step 3: Implement the dataclasses and loader; add `[tokenizer]` to `pack.toml`**

TOML shape: `folding` is an array of two-element arrays (order matters, an inline table hides
that); `[[tokenizer.suffixes]]` tables with `longer_than` and `endings`; the other keys are
arrays. A comment above each says what it is for, in the style of `[chunking.sentences]`.

- [ ] **Step 4: Run to verify it passes**

Run: `cd services/rag && uv run pytest tests/test_tokenizer_parity.py tests/test_core_boundary.py -q`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add services/rag/rag/domain.py services/rag/domains/steuer/pack.toml services/rag/tests/test_tokenizer_parity.py
git commit -m "Pack: tokenizer vocabulary, checked against the TypeScript lists"
```

---

### Task 3: The Python tokenizer

**Files:**
- Create: `services/rag/rag/retrieval/__init__.py`
- Create: `services/rag/rag/retrieval/tokenizer.py`
- Create: `services/rag/tests/test_tokenizer.py`
- Modify: `services/rag/tests/test_tokenizer_parity.py`

**Interfaces:**
- Consumes: `TokenizerRules`, `SuffixStep` (Task 2).
- Produces, for the BM25 PR:
  ```python
  class Tokenizer:
      def __init__(self, rules: TokenizerRules) -> None: ...
      def fold(self, text: str) -> str: ...
      def stem(self, word: str) -> str: ...
      def split_compound(self, word: str) -> list[str]: ...
      def references(self, text: str) -> list[str]: ...
      def join_amounts(self, text: str) -> str: ...
      def tokenize(self, text: str) -> list[str]: ...
  ```
  Module constant `JS_SPACE`: a character class equal to JavaScript's `\s`
  (`[\t\n\v\f\r    -     　﻿]`).

- [ ] **Step 1: Write the failing tests**

`test_tokenizer.py`, on the steuer pack, one pytest function per case of
`apps/web/scripts/test-german.ts` with its exact assertions (stopwords with umlauts; amounts;
reference words; dates and short groups; sentence numbers), plus:
```python
def test_blocked_amount_then_real_amount() -> None:
    assert tok.join_amounts("nach absatz 2 200 000 euro und 30 000 euro") == "nach absatz 2 200000 euro und 30000 euro"

def test_separator_only_input_gives_no_tokens() -> None:
    for text in ["", "   ", "§", "¹²³"]:
        assert tok.tokenize(text) == []

def test_core_tokenizer_runs_on_any_vocabulary() -> None:
    rules = TokenizerRules(folding=(), stopwords=("the",), suffixes=(SuffixStep(3, ("s",)),),
                           compounds=(), linking_morphemes=(), law_abbreviations=(), amount_blockers=())
    assert Tokenizer(rules).tokenize("The rules") == ["rule"]
```
In `test_tokenizer_parity.py`:
```python
def test_python_tokens_match_typescript() -> None:
    tok = Tokenizer(load_pack(...).tokenizer)
    mismatches = [e["source"] for e in fixture["texts"] if " ".join(tok.tokenize(e["text"])) != e["tokens"]]
    assert mismatches == [], f"{len(mismatches)} texts differ, first: {mismatches[:5]}"
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd services/rag && uv run pytest tests/test_tokenizer.py tests/test_tokenizer_parity.py -q`
Expected: FAIL (`rag.retrieval.tokenizer` not found).

- [ ] **Step 3: Implement `rag/retrieval/tokenizer.py`**

A direct, commented port of `german.ts`, same function order. Decisions the port cannot infer:
- Every pattern is compiled with `re.ASCII`; digits are `[0-9]`; whitespace is `JS_SPACE`.
- `stem`: for each step in order, if `len(s) > step.longer_than`, `re.sub("(" + "|".join(endings) + ")$", "", s, count=1)`.
- `split_compound`: algorithm constants stay in the core as named constants mirroring TS
  (minimum word length 10, minimum part length 4, rest longer than 3, at most 8 rounds,
  more than 70 % consumed, at least 2 parts); among matching compounds the longest wins, the
  first in list order on a tie (TS sorts stably).
- `join_amounts`: Python `re` rejects the variable-width lookbehind. Search candidates with
  `(?<![0-9])([0-9]{1,3})((?:[.   ][0-9]{3}(?![0-9]))+)`; a candidate whose preceding
  text ends with `<blocker>` + one `JS_SPACE` character is skipped and the search resumes at its
  start + 1 (what the JS engine does when a lookbehind fails); otherwise replace it by head +
  digits of the groups and resume after it.
- `tokenize`: references of the raw text first, then the words of
  `join_amounts(fold(text)).replace("§", " ")` split on `[^a-z0-9]+`, as in TS.

- [ ] **Step 4: Run to verify they pass**

Run: `cd services/rag && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy rag tests`
Expected: all pass. If the parity test lists mismatches, fix the port, not the fixture. If a
mismatch shows a TS rule is itself wrong, stop and report it to the owner (Global Constraints).

- [ ] **Step 5: Commit**

```bash
git add services/rag/rag/retrieval services/rag/tests/test_tokenizer.py services/rag/tests/test_tokenizer_parity.py
git commit -m "Python port of the German tokenizer, token-for-token parity with TypeScript"
```

---

### Task 4: Documentation

**Files:**
- Modify: `CLAUDE.md` (architecture tree: `rag/retrieval/tokenizer.py`; "Two corpus readers"
  paragraph: the tokenizer is mirrored the same way, vocabulary in `[tokenizer]`, fixture
  regenerated with `npm --prefix apps/web run export:tokens`; "German tokenises badly": the
  port now exists)
- Modify: `docs/ROADMAP.md` (Phase 2 task 1: done, with the parity test's name)

- [ ] **Step 1: Edit both files** as above, in English, matching the surrounding style.
- [ ] **Step 2: Commit**

```bash
git add CLAUDE.md docs/ROADMAP.md
git commit -m "Docs: the Python tokenizer and its parity fixture"
```
