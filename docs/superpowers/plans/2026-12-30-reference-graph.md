# Reference Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Read the references between passages, follow them one hop from the best results, and decide by a fixed rule whether that beats simply reading 15 passages.

**Architecture:** A reader turns text into references, knowing only the text and the pack's words. A graph resolves them against the indexed passages, in memory, when loading. A function appends up to 3 linked passages to the first 12. A check measures it against the first 15.

**Tech Stack:** Python 3.12, `re`, numpy, pytest. No new dependency.

**Spec:** `docs/superpowers/specs/2026-12-30-reference-graph-design.md`

## Global Constraints

- Code under `rag/` never imports `domains/` and knows no German law or word: both come from `[references]` in `pack.toml`.
- `rag/retrieval/tokenizer.py`, `hybrid.py`, `rerank.py` and everything under `apps/web` and `corpus/` stay unchanged.
- 15 passages: the first 12 of today's ranking (`header-header-averaged-cited`) unchanged, then at most 3 linked ones reached from the first 3, then the next of the ranking.
- What the caller may not see is left out before anything is chosen (ADR 0006).
- Nothing generated from the graph is committed.
- No search is run on a linked question before the owner has accepted all 12. Nobody but the owner changes `reviewed`.
- Rule: golden found in 15 not lower than `wider`; at least 3 more of 24 on the linked questions; a later candidate replaces only with at least 3 more of 24 and no fewer golden.
- Code, docs and commits in English. No machine name, address or user name in the repository.
- Checks, from `services/rag`, in parallel: `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy rag tests domains`.
- Commits end with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`. Nothing is pushed.

## Review Focus

1. A list that goes on after a detail: "§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2" in § 19 UStG means three Absätze of § 14a, none of § 19. (Task 1)
2. A number that is no reference: "Absatz 2 200 000 Euro", "nach Absatz 2 25 000 Euro". (Task 1)
3. A noun after a reference that is no law: "§ 149 Absatz 4 der Steuerpflichtige", "zu dem in der Anordnung bestimmten". (Task 1)
4. A public passage linked with an internal one, asked by a client, in both directions; staff does get it. (Task 3)
5. A question whose first passages have no link, or whose ranking has fewer than 15 passages. (Task 3)

## Files

| File | Responsibility |
|---|---|
| `rag/domain.py` | `ReferenceRules`, `[references]`, `eval.linked_set` |
| `rag/ingest/references.py` | text → references |
| `rag/retrieval/graph.py` | references → links; following them |
| `rag/eval/reference_sample.py` | random samples to read, links to draw questions from |
| `rag/eval/graph_check.py` | the measurement, the rule, the report |
| `domains/steuer/reference_growth.py` | the growth check on downloaded laws |
| `eval/datasets/linked.jsonl` | the 12 questions, in the golden set's format |

The spec puts the growth check in a section of the same report. It gets a report of its own, because the core may not import the tax pack.

---

### Task 1: Reading references

**Files:**
- Create: `services/rag/rag/ingest/references.py`, `services/rag/tests/test_references.py`
- Modify: `services/rag/rag/domain.py`, `services/rag/domains/steuer/pack.toml`

**Interfaces:**
- `rag/domain.py`:

```python
@dataclass(frozen=True)
class ReferenceRules:
    paragraph: str                       # "§ {n} {law}", the citation of a document
    laws: Mapping[str, tuple[str, ...]]  # "AO" -> ("AO", "Abgabenordnung"): every way to write it
    law_endings: tuple[str, ...]         # a noun that ends like this is a law, known or not
    not_laws: tuple[str, ...]            # "Anordnung"
    own_tiers: tuple[str, ...]           # tiers where a missing law or § means the own one
    section_words: tuple[str, ...]       # "Absatz", "Absätze", "Absätzen", "Absatzes", "Abs."
    detail_words: tuple[str, ...]        # "Satz", "Nummer", "Buchstabe", ... read, not kept
    and_words: tuple[str, ...]
    range_words: tuple[str, ...]
    articles: tuple[str, ...]            # "der", "des"
    foreign: tuple[str, ...]             # "Artikel", "Abschnitt": their sections are not ours
    outdated: tuple[str, ...]            # "a. F."
    margin_words: tuple[str, ...]        # "Rz.", "Rzn.", "Rn."
    margin_tiers: tuple[str, ...]
    documents: Mapping[str, str]         # "BMF-Schreibens vom 15. Oktober 2024" -> its citation
```

  `DomainPack.references: ReferenceRules | None = None`. Unknown keys and tiers raise `PackError`, as in the other tables.
- `rag/ingest/references.py`:

```python
@dataclass(frozen=True)
class Reference:
    document: str          # citation of a document: "§ 19 UStG", "GoBD"
    section: str | None    # "3", "4a", "78"; None: the whole document
    upto: str | None       # last section of a range
    start: int             # where the words stand in the text
    end: int

@dataclass(frozen=True)
class Reading:
    references: tuple[Reference, ...]
    left_out: Mapping[str, int]   # reason -> count: "unknown law", "no law", "foreign", "outdated"

class ReferenceReader:
    def __init__(self, rules: ReferenceRules) -> None: ...
    def read(self, text: str, tier: str, citation: str, law: str | None = None) -> Reading: ...
```

  `citation` is the citation of the document the text is from; `law` its law, or `None` outside statutes. `own_law(document: Document, pack: DomainPack) -> str | None` takes it from the group `law` of the marker's `citation_split`.
- In the pack, both "BMF-Schreibens vom 15. Oktober 2024" and "... 2025" name `BMF E-Rechnung 2024`: the corpus holds the letter of 2024 as amended by that of 2025, and the new margin numbers (6a, 6b, 35a) are only there. Check the exact citations with `grep fundstelle corpus/E-Rechnung-*.md`.
- §§ ranges are written out in whole numbers ("§§ 145 bis 147": three references). Section ranges stay ranges, because only the index knows whether there is an Absatz 2a.

- [ ] **Step 1: Failing tests.** One parametrised test on `(text, expected)` with `expected` a list of `(document, section, upto)`, read as § 18 UStG:

```python
OWN = [
    ("nach § 14 Absatz 4 Satz 1 Nummer 2 UStG", [("§ 14 UStG", "4", None)]),
    ("§ 18 Abs. 4a ist", [("§ 18 UStG", "4a", None)]),
    ("die Absätze 1 bis 4 gelten", [("§ 18 UStG", "1", "4")]),
    ("nach Absatz 2 und den Absätzen 5, 5a", [("§ 18 UStG", s, None) for s in ("2", "5", "5a")]),
    ("§§ 14, 14a UStG", [("§ 14 UStG", None, None), ("§ 14a UStG", None, None)]),
    ("§§ 145 bis 147 AO", [(f"§ {n} AO", None, None) for n in (145, 146, 147)]),
    ("§ 4 Absatz 7 und § 41 EStG", [("§ 4 EStG", "7", None), ("§ 41 EStG", None, None)]),
    ("§§ 14 Absatz 4 und 14a UStG", [("§ 14 UStG", "4", None), ("§ 14a UStG", None, None)]),
    ("§ 149 Absatz 1 Satz 2 der Abgabenordnung", [("§ 149 AO", "1", None)]),
    ("(§ 14a Absatz 1 Satz 3, Absatz 3 Satz 2 und Absatz 7 Satz 2)",
     [("§ 14a UStG", s, None) for s in ("1", "3", "7")]),
    ("§ 4 Absatz 3 Satz 5, Absatz 7 EStG", [("§ 4 EStG", "3", None), ("§ 4 EStG", "7", None)]),
    ("Absatz 2 200 000 Euro", [("§ 18 UStG", "2", None)]),
    ("nach § 149 Absatz 4 der Steuerpflichtige", [("§ 149 UStG", "4", None)]),
    ("§\u00a019 Abs.\u00a03 UStG", [("§ 19 UStG", "3", None)]),
]
NONE = [
    ("§ 18 des Außensteuergesetzes", "unknown law"),
    ("§ 31 Absatz 1 UStDV", "unknown law"),
    ("§ 33 Genossenschaftsgesetz", "unknown law"),
    ("Artikel 199b Absatz 3 der Richtlinie", "foreign"),
    ("§ 14 Absatz 3 UStG a. F.", "outdated"),
]
```

  Read as the letter `BMF E-Rechnung 2026`: "§ 14 Absatz 1 UStG" → § 14 UStG, 1; "§ 14 Absatz 1 gilt" → nothing, "no law"; "Absatz 2 gilt" → nothing; "Abschnitt 14.8 Absatz 8 UStAE" → "foreign"; "Rz. 78" and "Rzn. 3 bis 5" → the own letter; "Rn. 48 des BMF-Schreibens vom 15. Oktober 2024" → `BMF E-Rechnung 2024`, 48. In every case `text[start:end]` begins with "§", a section word or a margin word and contains the section.
- [ ] **Step 2: Failing tests for the pack:** without `[references]`, `pack.references is None`; an unknown key or tier raises `PackError`.
- [ ] **Step 3: Run,** `uv run pytest -q tests/test_references.py`. Expected: FAIL, the module does not exist.
- [ ] **Step 4: Implement.** Find the start words ("§", section word, margin word) with one regular expression; from there read piece by piece: numbers with and/range words, sections, details, then the law. Within a chain joined only by commas and and-words, a law at the end counts for every § before it that has none; a section without § belongs to the § before it. A law is, in this order: a known name; an unknown abbreviation (two or more capitals); an optional article and a noun with a `law_endings` ending that is not in `not_laws`. No single large expression: each piece gets a named pattern and a comment with an example.
- [ ] **Step 5: Run** the tests again. Expected: PASS. Then the four checks and commit: `References between paragraphs, read from the text`

### Task 2: The graph, and how right it is

**Files:**
- Create: `services/rag/rag/retrieval/graph.py`, `services/rag/rag/eval/reference_sample.py`, `services/rag/tests/test_graph.py`

**Interfaces:**
- Consumes: `ReferenceReader`, `Reference`, `own_law` (Task 1).
- Produces:

```python
@dataclass(frozen=True)
class Link:
    source: str   # chunk ids
    target: str
    words: str    # the reference as written: "Absatz 2 Nummer 1"

class ReferenceGraph:
    links: tuple[Link, ...]              # by source in corpus order, then by place in the text
    whole: tuple[tuple[str, str], ...]   # (chunk id, citation): a whole paragraph, not followed
    missing: Counter[str]                # citation -> how often a target was not there
    left_out: Counter[str]
    @classmethod
    def build(cls, documents: Sequence[Document], chunks: Sequence[Chunk], pack: DomainPack) -> ReferenceGraph: ...
    def forward(self, chunk_id: str) -> tuple[Link, ...]: ...
    def backward(self, chunk_id: str) -> tuple[Link, ...]: ...
```

- [ ] **Step 1: Failing tests** on small documents made in the test:
  - "Absätze 1 bis 3" links to 1, 2, 2a and 3 where they exist; a range whose first or last section does not exist counts as missing and links to nothing;
  - "§ 19 UStG" with several Absätze goes to `whole`, with a single passage to `links`;
  - a missing "§ 146 Abs. 4 AO" is counted; after adding the document, the same text gives a link, with nothing else changed;
  - no link from a passage to itself; two references to one target give one link with the first words;
  - `backward(b)` holds exactly the links whose target is `b`;
  - the minimal pack, without `[references]`, gives an empty graph.
- [ ] **Step 2: Failing tests** on the real corpus: `UStG-13b#abs5` links forward to `UStG-13b#abs2`; `UStG-19#abs1` links to `UStG-14a#abs3` and not to `UStG-19#abs3` through "Absatz 3 Satz 2"; `E-Rechnung-2026#rz4` links to `E-Rechnung-2024#rz48`; every link's source and target are indexed chunks.
- [ ] **Step 3: Run,** expected FAIL; **implement;** run, expected PASS.
- [ ] **Step 4: `python -m rag.eval.reference_sample links|passages --seed N`** prints 60 links (source, words with 60 characters around them, target) or 30 whole passages with the references found.
- [ ] **Step 5: Read both samples with seed 1** against the texts. At least 57 of 60 links must be right. Each mistake becomes a test in Task 1's table, then a fix, then a new seed. Keep for the report: seeds, counts, what was wrong, references in the 30 passages and how many were missed.
- [ ] **Step 6: The four checks, commit** `Reference graph: links between indexed passages, missing targets kept`

### Task 3: Following links from the best results

**Files:**
- Modify: `services/rag/rag/retrieval/graph.py`
- Test: `services/rag/tests/test_graph.py`

**Interfaces:**

```python
KEPT, SEEDS, ADDED = 12, 3, 3
FORWARD, BACKWARD = "forward", "backward"

@dataclass(frozen=True)
class Passage:
    chunk: Chunk
    link: Link | None = None        # why it was added; None: from the ranking
    direction: str | None = None

def with_linked(
    ranking: Sequence[Chunk],            # best first, already filtered for the caller
    graph: ReferenceGraph,
    directions: Sequence[str],
    chunks: Mapping[str, Chunk],         # every indexed passage by id
    similarity: Callable[[Chunk], float],
    visible: Set[str],                   # no default
) -> list[Passage]: ...
```

- [ ] **Step 1: Failing tests,** with an invented ranking of 20 passages, links and similarities:
  - the first 12 are the ranking's, whatever the links;
  - of five linked passages the three most similar come 13th to 15th, most similar first; equal ones in the order they were reached;
  - one linked passage: it is 13th, then the ranking's 13th and 14th; one that is itself 14th in the ranking appears once;
  - no links: exactly the first 15; a ranking of 5 without links gives 5, with one link gives 6;
  - a link of the 4th passage is not followed; a link of a linked passage neither;
  - a target already among the 12 is not added;
  - an internal target is not added for a client and does not take a place, forward and backward; staff gets it;
  - reached twice, the reason is the one from the better placed passage, forward before backward.
- [ ] **Step 2: Run,** expected FAIL; **implement;** run, expected PASS.
- [ ] **Step 3: The four checks, commit** `Linked passages appended to the best twelve, with their reason`

### Task 4: Does it scale?

**Files:**
- Create: `services/rag/domains/steuer/reference_growth.py`, `services/rag/tests/test_reference_growth.py`, generated `eval/reports/<date>-reference-growth.md`

**Interfaces:**
- Consumes: `ReferenceReader`; `_law_xml`, `CACHE`, `MANIFEST`, `_text` of `domains/steuer/benchmark_laws.py` (made public if used).
- `paragraphs(xml: bytes) -> Law`: abbreviation (`jurabk` without its year), full title (`kurzue`), and per "§" its passages. Articles are skipped.
- `grow(laws, sizes, seed) -> list[Row]`: a row per size with, for forward (different paragraphs cited per passage) and backward (different passages per cited paragraph), median, 95th percentile and maximum; and the share of cited paragraphs that are present.

- [ ] **Step 1: Failing tests** on three invented laws: a reference by full title in the genitive ("des Beispielgesetzes") is counted; its target is present only once that law is added; whole laws are added, larger collections contain the smaller; a paragraph that is also in the corpus counts once.
- [ ] **Step 2: Implement.** Every collected law's abbreviation and title, also with "s" and "es", are added to the rules for this check only. Laws are shuffled with a fixed seed, so that the 5,000 are not all from one law. Never downloads: without the cache it stops and names the `fetch` command.
- [ ] **Step 3: Run,** and write a `## Reading` into the report: does forward stay level, does backward grow, does the share of present targets rise? If not, say that the growth argument is wrong.
- [ ] **Step 4: The four checks, commit** `Growth of the reference graph on 50,000 passages of German law`

### Task 5: The rule, before the measurement

**Files:**
- Create: `services/rag/rag/eval/graph_check.py`, `services/rag/tests/test_graph_check.py`
- Modify: `services/rag/rag/domain.py` and `pack.toml` (`eval.linked_set`, optional path), `rag/embed/__main__.py`, `rag/rerank/__main__.py`, `Makefile` (`eval-graph`)

**Interfaces:**
- `DomainPack.linked_set: Path | None = None`. While it is set, `needed_questions` and `asked_questions` include its questions, so `make embed` and `make rerank` keep them current. Removing the line ends the experiment.
- `CANDIDATES = {"forward": (FORWARD,), "backward": (BACKWARD,), "both": (FORWARD, BACKWARD)}`

```python
@dataclass(frozen=True)
class Found:
    name: str
    golden: int    # of the expected golden paragraphs, among the 15
    linked: int    # of the linked questions' expected paragraphs
    chars: float   # sent per golden question

def choose(results: Sequence[Found], wider: Found) -> tuple[str | None, list[str]]: ...
def accepted(cases: Sequence[Case]) -> None: ...   # SystemExit naming the ids still unreviewed
```

- [ ] **Step 1: Failing tests:** golden one lower is out, whatever the gain; +3 linked passes, +2 does not; a later one replaces only with +3 more and no fewer golden; one that passes linked but loses golden gives the sentence "helps linked questions and costs others"; nobody passes gives `None`; `accepted` stops on one unreviewed case, and `main` calls it before any search.
- [ ] **Step 2: Failing test on the real corpus:** for every client golden question and every candidate, no internal passage, at most 15, none twice, first 12 as in the ranking.
- [ ] **Step 3: Implement,** report through `write_report`: extraction counts (links within and between documents, whole paragraphs, reasons left out, the 15 most cited missing paragraphs); the table with `today` (first 12) and `wider`; the rule step by step; per candidate the paragraphs gained and lost against `wider` by question; how many of the 15 came from a link; the added passages of q025, q027, q028 and q058 with their reasons; median and 95th percentile of the added time. Extraction counts can be printed without the linked set.
- [ ] **Step 4: The four checks, commit** `Graph check: three candidates, one rule fixed in advance`

### Task 6: Twelve questions, for the owner to review

**Files:**
- Create: `eval/datasets/linked.jsonl`, `services/rag/tests/test_linked_set.py`
- Modify: `services/rag/rag/eval/reference_sample.py` (`draw`), `eval/datasets/README.md`

**Interfaces:**
- `drawn(graph, chunks, cases, seed) -> tuple[list[Link], list[Link]]`: links within a document and between two, each shuffled; public ends only, one link per pair of passages, without pairs a golden question expects together.

- [ ] **Step 1: Failing test for `drawn`:** the same seed gives the same order; no internal end; no golden pair; A→B and B→A count once.
- [ ] **Step 2: Implement; draw with seed 1.** Go down each list and write a question for the first 6 where a client could need both ends. Skipped links and why go into `eval/datasets/README.md`.
- [ ] **Step 3: Write the cases** in the golden format: `l01` to `l12`, `type` `multi_hop`, `audience` `client`, both ends in `expected_spans`, `key_facts` quoted verbatim, at least one from each end, `reviewed: false`, the link in `notes`. No paragraph numbers in the question. No search is run.
- [ ] **Step 4: Test the file:** 12 cases, 6 and 6; exactly 2 expected spans, joined by a link; public; every key fact stands verbatim in one of its two passages and each passage has one; no `para:` token in a question; no five words in a row shared with a golden question (`shares_wording`). `reviewed` is not tested.
- [ ] **Step 5: The four checks, commit** `Twelve questions whose answer spans a reference, not yet reviewed`
- [ ] **Step 6: STOP. The owner reviews.** Render `uv run python -m rag.eval.review_sheet --dataset ../../eval/datasets/linked.jsonl --out ../../eval/runs/linked-review.html`, send it, and list the 12 in plain French with both passages and why each is needed. The owner sets `reviewed`; give the command. Corrections are made before any search. Ask for the compute machine at the same time.

### Task 7: The measurement

**Files:**
- Modify: `services/rag/domains/steuer/pack.toml` (`linked_set`), generated `embeddings/`, `rerank/`, report `eval/reports/<date>-reference-graph.md`

- [ ] **Step 1: Set `linked_set`,** then `make embed` and `make rerank`, in the background, one after the other. Expected: 12 vectors and at most 1,440 scores added, none removed; run again, 0 added.
- [ ] **Step 2: `make eval-graph`** twice. Expected: the same report both times except for the times. `git restore apps/web/data/corpus.json` if only its date changed.
- [ ] **Step 3: Check two gains and two losses by hand** against the texts, if there are any.
- [ ] **Step 4: The four checks, commit** `Reference graph measured on golden and linked questions`

### Task 8: The result, written down

**Files:**
- Create: `docs/adr/0017-<result>.md`
- Modify: the report (`## Reading`), `docs/adr/README.md`, `docs/ROADMAP.md`, `CLAUDE.md`, `README.md`, `eval/datasets/README.md`; if nothing passed, `pack.toml`, `embeddings/`, `rerank/`

- [ ] **Step 1: Read the result** in the report: quality of the extraction with the samples of Task 2, the rule, what the questions can and cannot show, the growth check, that the figures of the trial were known when the rule was written.
- [ ] **Step 2: If nothing passed:** remove `linked_set`, run `make embed` and `make rerank` (they only remove). `git diff --stat origin/main` shows both stores unchanged. `graph_check` then says how to measure again.
- [ ] **Step 3: ADR 0017, roadmap** (task 7 checked, the exit criterion's comparison table), `CLAUDE.md` (a new law needs a line in `[references]`; two readers of references exist and why), READMEs.
- [ ] **Step 4: Private notebook** (`learning/`, never committed): the reference graph, one hop, forward and backward, the fair opponent. Compile twice.
- [ ] **Step 5: The four checks; commit** `Report and ADR 0017: the reference graph`

## Closing checks

- `git status --short` is empty; `git diff --stat origin/main -- apps/web corpus` is empty.
- `git grep -nE "192\.168|TAXHUB_COMPUTE_HOST=[a-z]" -- services docs eval` shows no machine name beyond `local` and existing placeholders.
- `git check-ignore learning` prints `learning`, or the folder is in `.git/info/exclude`.
- One fresh review of the whole branch against spec and plan.
