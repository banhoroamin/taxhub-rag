"""Choose the model that rewrites questions, on twelve questions made up for it.

Choosing on the golden set would test twice as many candidates there, and the best of many looks
good by chance. These twelve were written before either model had seen them, and the prompts are
adjusted on them alone (docs/superpowers/specs/2026-12-23-query-transformation-design.md).

Out is a model with more than one answer that is unusable or not in German. Of two that are left
the one with the higher MRR wins (the right passage's place among the 30 the reranker would get,
averaged over the three techniques), but the preferred one unless the other is more than 0.05
better: twelve questions cannot tell less apart.

Usage, the preferred model first:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.eval.rewrite_trial --round 1
        --model <name>=<digest> --model <name>=<digest> [--not-german <name>=<count>]
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from statistics import mean

from rag.compute import HOST_VARIABLE
from rag.domain import SERVICE_ROOT, active_pack
from rag.embed.inputs import key as vector_key
from rag.embed.store import load_store
from rag.embed.update import compute_on as embed_on
from rag.embed.update import update as update_vectors
from rag.eval.metrics import reciprocal_rank
from rag.eval.report import write_report
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rewrite import TOP_STAGE, Rewriting, search_texts
from rag.retrieval.hybrid import HybridHit
from rag.retrieval.rerank import DEPTH
from rag.retrieval.tokenizer import Tokenizer
from rag.rewrite.inputs import TECHNIQUES, Model, Request, key, load_prompts
from rag.rewrite.store import load_rewrites
from rag.rewrite.update import compute_on, update

REPO_ROOT = Path(__file__).resolve().parents[4]
TRIAL_SET = REPO_ROOT / "eval" / "datasets" / "rewrite-trial.jsonl"
CACHE = SERVICE_ROOT / ".cache" / "rewrite-trial"
"""The trial's texts and vectors: of no use once a model is chosen, so never committed. What the
models wrote is in the report."""
MARGIN = 0.05
MAX_BAD = 1


@dataclass(frozen=True)
class TrialCase:
    id: str
    question: str
    expected_spans: tuple[str, ...]
    """Public passages; any of them answers the question."""


@dataclass(frozen=True)
class TrialResult:
    model: str
    unusable: int
    not_german: int
    """Counted by reading the answers."""
    mrr: Mapping[str, float]
    """By technique."""


def load_trial(path: Path) -> list[TrialCase]:
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    return [TrialCase(row["id"], row["question"], tuple(row["expected_spans"])) for row in rows]


def shares_wording(a: str, b: str, words: int = 5) -> bool:
    """Do both contain the same ``words`` words in a row, whatever case and punctuation?"""

    def runs(text: str) -> set[tuple[str, ...]]:
        found = re.findall(r"\w+", text.lower())
        return {tuple(found[i : i + words]) for i in range(len(found) - words + 1)}

    return bool(runs(a) & runs(b))


def pick(preferred: TrialResult, other: TrialResult) -> tuple[str | None, str]:
    """The model to use, and why."""
    left = [r for r in (preferred, other) if r.unusable + r.not_german <= MAX_BAD]
    if len(left) < 2:
        winner = left[0].model if left else None
        return winner, "more than one bad answer puts a model out"
    # Rounded: 0.55 - 0.5 is not exactly 0.05 for a computer.
    ahead = round(mean(other.mrr.values()) - mean(preferred.mrr.values()), 6)
    if ahead > MARGIN:
        return other.model, f"MRR {ahead:.3f} higher, more than {MARGIN}"
    return preferred.model, f"preferred, and the other is not more than {MARGIN} better"


def _pairs(values: Sequence[str]) -> dict[str, str]:
    return dict(value.rsplit("=", 1) for value in values)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--round", type=int, required=True, help="which version of the prompts")
    parser.add_argument("--model", action="append", required=True, metavar="NAME=DIGEST")
    parser.add_argument("--not-german", action="append", default=[], metavar="NAME=COUNT")
    args = parser.parse_args()
    models = [Model(name, digest) for name, digest in _pairs(args.model).items()]
    not_german = Counter({name: int(count) for name, count in _pairs(args.not_german).items()})
    host = os.environ.get(HOST_VARIABLE)
    if len(models) != 2 or not host:
        raise SystemExit(f"needs two different models, and {HOST_VARIABLE}")
    pack = active_pack()
    if pack.embeddings_dir is None or pack.rewrite_dir is None or pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings], [rewrite] and [tokenizer]")
    trial, prompts, tokenizer = (
        load_trial(TRIAL_SET),
        load_prompts(pack.rewrite_dir),
        Tokenizer(pack.tokenizer),
    )

    asked = [Request(name, prompts[name], case.question) for name in TECHNIQUES for case in trial]
    stores = {}
    for i, model in enumerate(models):
        update(CACHE / str(i), model, {key(r, model): r for r in asked}, compute_on(host, model))
        stores[model.name] = load_rewrites(CACHE / str(i))
    texts = [case.question for case in trial]
    for stored in stores.values():
        texts += [t for r in stored.rewrites.values() for t in search_texts(r, tokenizer)]
    update_vectors(CACHE, {vector_key(text): text for text in texts}, embed_on(host))

    committed = load_store(pack.embeddings_dir)
    lexical, chunks = build_index(pack)
    index = hybrid_index(TOP_STAGE, lexical, chunks, committed)
    vectors = {**committed, **load_store(CACHE)}

    def place(hits: Sequence[HybridHit], case: TrialCase) -> float:
        return reciprocal_rank([hit.chunk.id for hit in hits], set(case.expected_spans))

    results, shown = [], dict[str, dict[str, list[tuple[float, str]]]]()
    for model in models:
        rewriting = Rewriting(index, tokenizer, vectors, stores[model.name], prompts)
        shown[model.name] = {
            technique: [
                (
                    place(rewriting.hits(technique, case.question, "client"), case),
                    " / ".join(rewriting.texts(technique, case.question)) or "unusable",
                )
                for case in trial
            ]
            for technique in TECHNIQUES
        }
        results.append(
            TrialResult(
                model.name,
                sum(not search_texts(r, tokenizer) for r in stores[model.name].rewrites.values()),
                not_german[model.name],
                {name: mean(p for p, _ in rows) for name, rows in shown[model.name].items()},
            )
        )
    alone = Rewriting(index, tokenizer, vectors, stores[models[0].name], prompts)
    before = [
        place(alone.index.search(c.question, vectors[vector_key(c.question)], {"public"}, DEPTH), c)
        for c in trial
    ]
    winner, why = pick(*results)

    rounds_file = CACHE / "rounds.json"
    rounds = json.loads(rounds_file.read_text()) if rounds_file.is_file() else {}
    rounds[str(args.round)] = [asdict(result) for result in results]
    rounds_file.write_text(json.dumps(rounds, indent=1), encoding="utf-8")
    lines = [
        f"# Which model rewrites questions: {date.today().isoformat()}",
        "",
        f"{len(trial)} invented questions (`eval/datasets/rewrite-trial.jsonl`), away from the "
        "golden set. MRR of the right passage among the 30 the reranker would get, without the "
        f"reranker. The question searched alone: {mean(before):.3f}. A round is a version of the "
        "prompts, the same for both models. Versions: "
        + ", ".join(f"`{model.name}` {model.digest}" for model in models)
        + ".",
        "",
        "| Round | Model | Unusable (of 36) | Not German | "
        + " | ".join(f"`{name}`" for name in TECHNIQUES)
        + " | Average |",
        "|---:|---|" + "---:|" * (len(TECHNIQUES) + 3),
    ]
    for number, rows in sorted(rounds.items()):
        for row in rows:
            mrr = [row["mrr"][name] for name in TECHNIQUES]
            cells = " | ".join(f"{value:.3f}" for value in (*mrr, mean(mrr)))
            lines.append(
                f"| {number} | `{row['model']}` | {row['unusable']} | {row['not_german']} "
                f"| {cells} |"
            )
    lines += [
        "",
        f"**Round {args.round}: {f'`{winner}`' if winner else 'neither'}**, {why}.",
        "",
        "## What they wrote in the last round",
        "",
        "In brackets the right passage's reciprocal rank: 1 is first, 0.5 second, 0 not found.",
    ]
    for i, case in enumerate(trial):
        lines += ["", f'- {case.id} "{case.question}" (alone: {before[i]:.2f})']
        for name, techniques in shown.items():
            for technique, answers in techniques.items():
                text = answers[i][1].replace("\n", " ")
                lines.append(f"  - `{name}` `{technique}` ({answers[i][0]:.2f}): {text}")
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-rewrite-model-trial.md"
    write_report(out, "\n".join(lines) + "\n")
    print("\n".join(lines))
    print(out)


if __name__ == "__main__":
    main()
