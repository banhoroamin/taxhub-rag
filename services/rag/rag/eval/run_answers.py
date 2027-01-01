"""Have a model answer a set of questions, and judge the answers (:mod:`rag.eval.answers`).

Passages first, with the live search and its two models; then those stop, and the language model
writes with the graphics card for itself. All models get the same passages. What they wrote is kept
in ``eval/runs/`` and only asked again when the prompt, the passages or the model changed.

Usage:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.eval.run_answers trial \
        --local ministral-3:8b --local qwen3.5:9B
    … golden                       # the model of the service's settings (TAXHUB_WRITER…)
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path
from typing import Any

from rag.api.__main__ import CHROMA_DIR, writer_from
from rag.api.app import TOP
from rag.api.settings import WriterSettings, load_settings
from rag.compute import HOST_VARIABLE, LOCAL
from rag.domain import DomainPack, active_pack
from rag.eval.answers import Numbers, Summary, choose, judge, misses, table
from rag.eval.dataset import Case, accepted, load_cases
from rag.eval.report import write_report
from rag.eval.run_hybrid import REPO_ROOT
from rag.eval.service_check import SECONDS_TO_START, running, stop, wait_for
from rag.generate.answer import SCHEMA, Answer, Answerer, Claim, rendered
from rag.ingest.chunking import Chunk, chunk_corpus
from rag.ingest.markdown import read_corpus
from rag.models.__main__ import OLLAMA_PORT, ollama_alone
from rag.models.pause import PAUSE
from rag.models.remote import RemoteEmbedder, RemoteReranker, connect
from rag.models.server import PORT as MODELS_PORT
from rag.models.writer import OllamaWriter, Writer
from rag.retrieval.live import load_search

SETS = {"trial": ("fresh", "linked", "answer-trial"), "golden": ("golden",)}
"""Files next to the golden set. Prompts are changed on the trial only."""
RUNS = REPO_ROOT / "eval" / "runs"


def fingerprint(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:16]


def cases_of(pack: DomainPack, name: str, chunks: Sequence[Chunk]) -> list[Case]:
    known = {chunk.id for chunk in chunks}
    files = [pack.golden_set.with_name(f"{file}.jsonl") for file in SETS[name]]
    cases = [case for file in files for case in load_cases(file, known_span_ids=known)]
    accepted(cases)
    return cases


def passages_of(
    pack: DomainPack, name: str, cases: Sequence[Case], chunks: Sequence[Chunk]
) -> dict[str, list[str]]:
    """Ids of the first ``TOP`` passages of each question, as the service would give them."""
    path = RUNS / f"answers-{name}-passages.json"
    version = fingerprint(
        [(c.id, c.question, c.audience) for c in cases], [(c.id, c.text) for c in chunks], TOP
    )
    kept = _read(path, version)
    if kept is not None:
        return dict(kept["passages"])
    with (
        connect(f"http://127.0.0.1:{MODELS_PORT}") as client,
        running("rag.models", {}),
    ):
        embedder, reranker = RemoteEmbedder(client), RemoteReranker(client)
        wait_for(
            lambda: embedder.ready() and reranker.ready(),
            "the model server does not answer",
            SECONDS_TO_START,
        )
        search = load_search(pack, embedder, reranker, CHROMA_DIR)
        found = {case.id: search.search(case.question, case.audience) for case in cases}
    if other := [case for case, one in found.items() if one.mode != "full"]:
        raise SystemExit(f"not found with the full ranking: {', '.join(other)}. Nothing was kept")
    passages = {case: [hit.chunk.id for hit in one.hits[:TOP]] for case, one in found.items()}
    _write(path, version, {"passages": passages})
    return passages


def answers_of(
    writer: Writer,
    prompt: str,
    name: str,
    cases: Sequence[Case],
    passages: Mapping[str, Sequence[Chunk]],
) -> dict[str, Answer]:
    path = RUNS / f"answers-{name}-{writer.name.replace('/', '-').replace(':', '-')}.json"
    version = fingerprint(
        writer.name,
        prompt,
        SCHEMA,
        [(c.id, c.question, [rendered(p) for p in passages[c.id]]) for c in cases],
    )
    kept = _read(path, version) or {"answers": {}}
    # A question without a usable answer is asked again: that was a failure, not a decision.
    known = {c: _answer(raw) for c, raw in kept["answers"].items() if raw["status"] != "passages"}
    if len(known) == len(cases):
        return known
    # A clock that is always past the pause: one failure must not fail the next questions too.
    clock = itertools.count(0.0, 2 * PAUSE)
    answerer = Answerer(writer, prompt, lambda: next(clock))
    answerer.answer(cases[0].question, passages[cases[0].id])  # loads the model: not counted
    answers = {}
    for n, case in enumerate(cases, 1):
        answers[case.id] = known.get(case.id) or answerer.answer(case.question, passages[case.id])
        if n % 10 == 0:
            print(f"{writer.name}: {n} of {len(cases)}", file=sys.stderr, flush=True)
    if all(answer.status == "passages" for answer in answers.values()):
        raise SystemExit(f"{writer.name} answered nothing. Nothing was kept")
    _write(path, version, {"answers": {case: asdict(answer) for case, answer in answers.items()}})
    return answers


def _answer(raw: Mapping[str, Any]) -> Answer:
    fields: dict[str, Any] = {k: tuple(v) if isinstance(v, list) else v for k, v in raw.items()}
    fields["claims"] = tuple(Claim(c["text"], tuple(c["sources"])) for c in raw["claims"])
    return Answer(**fields)


def _read(path: Path, version: str) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    kept: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return kept if kept["version"] == version else None


def _write(path: Path, version: str, content: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"version": version, **content}, ensure_ascii=False, indent=1)
    path.write_text(text, encoding="utf-8")


@contextmanager
def ollama_reachable(host: str) -> Iterator[None]:
    with subprocess.Popen(ollama_alone(host), stdin=subprocess.DEVNULL) as tunnel:
        try:
            yield
        finally:
            stop(tunnel)


def report(name: str, summaries: Sequence[Summary], prompt: str) -> str:
    cases = len(summaries[0].verdicts)
    lines = [
        f"# Written answers, {name} set: {date.today().isoformat()}",
        "",
        f"{cases} questions, {TOP} passages each from the live search. Judged by code alone "
        "(`rag/eval/answers.py`): an answer is right if the decision is as expected, an expected "
        "paragraph is cited and no number lacks a source. Whether each sentence is true is not "
        f"measured here. Prompt `{fingerprint(prompt)}`. Produced by `make eval-answers`.",
        "",
        *table(summaries),
        "",
    ]
    if len(summaries) > 1:
        chosen = choose(summaries)
        lines += [
            "**Chosen by the rule fixed beforehand:** "
            + (f"`{chosen.model}`." if chosen else "none, all refuse too much."),
            "",
        ]
    for summary in summaries:
        lines += [f"## Not right: `{summary.model}`", "", *misses(summary), ""]
    return "\n".join(lines)


def main(arguments: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("set", choices=SETS)
    parser.add_argument("--local", action="append", default=[], help="a model in Ollama")
    args = parser.parse_args(arguments)
    host = os.environ.get(HOST_VARIABLE)
    if not host:
        raise SystemExit(f"set {HOST_VARIABLE} to the ssh name of the compute machine, or to local")
    pack = active_pack()
    if pack.answer_prompt is None or pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} needs [answer] and [tokenizer]")
    chunks = chunk_corpus(read_corpus(pack), pack)
    by_id = {chunk.id: chunk for chunk in chunks}
    cases = cases_of(pack, args.set, chunks)

    configured = load_settings(os.environ).writer
    chosen = [WriterSettings(model=model) for model in args.local] or [configured]
    if host == LOCAL:
        here = f"http://127.0.0.1:{OLLAMA_PORT}"
        chosen = [replace(one, url=here) if one.provider == "ollama" else one for one in chosen]
    writers = [writer_from(one) for one in chosen]

    ids = passages_of(pack, args.set, cases, chunks)
    passages = {case: [by_id[i] for i in found] for case, found in ids.items()}
    numbers = Numbers(pack.tokenizer)
    summaries = []
    local = any(isinstance(writer, OllamaWriter) for writer in writers)
    with ollama_reachable(host) if local and host != LOCAL else nullcontext():
        for writer in writers:
            if isinstance(writer, OllamaWriter):
                wait_for(writer.ready, f"{writer.name} is not there", 30)
            answers = answers_of(writer, pack.answer_prompt, args.set, cases, passages)
            verdicts = [judge(c, answers[c.id], passages[c.id], numbers) for c in cases]
            summaries.append(Summary(writer.name, verdicts))
    text = report(args.set, summaries, pack.answer_prompt)
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-answers-{args.set}.md"
    write_report(out, text)
    print(text)
    print(out)


if __name__ == "__main__":
    main()
