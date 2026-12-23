"""Bring the rewrites in line with the measured questions, the prompts and the model
(``make rewrite``). ``make embed`` and ``make rerank`` come after it.

Usage:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.rewrite

The host is only needed when a question, a prompt or the model is new or has changed.
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from rag.compute import HOST_VARIABLE, ComputeError
from rag.domain import DomainPack, active_pack
from rag.embed.store import StoreError
from rag.eval.run_bm25 import build_index
from rag.eval.run_rewrite import is_rewritten
from rag.ingest.chunking import Chunk
from rag.rerank.__main__ import asked_questions
from rag.retrieval.tokenizer import Tokenizer
from rag.rewrite.inputs import MODEL, TECHNIQUES, Request, key, load_prompts
from rag.rewrite.update import Answer, compute_on, update


def needed_rewrites(pack: DomainPack, chunks: Sequence[Chunk]) -> dict[str, Request]:
    """One request per technique for every measured question that is rewritten, by key."""
    if pack.rewrite_dir is None or pack.tokenizer is None:
        raise SystemExit(f"pack {pack.name} needs [rewrite] and [tokenizer]")
    prompts, tokenizer = load_prompts(pack.rewrite_dir), Tokenizer(pack.tokenizer)
    requests = [
        Request(technique, prompts[technique], question)
        for technique in TECHNIQUES
        for question, _ in asked_questions(pack, chunks)
        if is_rewritten(question, tokenizer)
    ]
    return {key(request, MODEL): request for request in requests}


def run(pack: DomainPack, host: str | None) -> None:
    needed = needed_rewrites(pack, build_index(pack)[1])
    assert pack.rewrite_dir is not None

    def compute(requests: dict[str, Request]) -> Answer:
        if not host:
            raise SystemExit(
                f"{len(requests)} rewrites are missing. Set {HOST_VARIABLE} to the ssh name of the "
                f"compute machine, or to local to use this one (needs Ollama with {MODEL.name})."
            )
        print(f"{len(requests)} rewrites to ask for on {host}", flush=True)
        return compute_on(host, MODEL)(requests)

    try:
        added, removed = update(pack.rewrite_dir, MODEL, needed, compute)
    except (StoreError, ComputeError) as error:
        raise SystemExit(f"{error}. The stored rewrites were not changed.") from None
    print(f"{len(needed)} rewrites needed: {added} added, {removed} removed")


if __name__ == "__main__":
    run(active_pack(), os.environ.get(HOST_VARIABLE))
