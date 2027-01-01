"""The whole chain, live: service, tunnel, model server (ADR 0020).

Starts the model server on the compute machine and the service here, then asks every golden question
over HTTP, as its audience. Four things decide, fixed before the first run
(docs/superpowers/specs/2027-01-01-rag-service-design.md):

1. the first ``TOP`` passages are those of the committed ranking, in the same order;
2. no internal passage reaches a client, with the models and without;
3. with the model server stopped, every question is still answered, by BM25;
4. once it is back, the service returns to the full ranking by itself.

The time of each question is measured here, as a caller sees it.

Usage:
    TAXHUB_COMPUTE_HOST=<ssh name, or local> python -m rag.eval.service_check
"""

from __future__ import annotations

import os
import secrets
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

import httpx

from rag.api.app import TOP
from rag.api.settings import MODELS_URL, PORT, STAFF_KEY
from rag.compute import HOST_VARIABLE
from rag.domain import active_pack
from rag.embed.store import load_store
from rag.eval.dataset import Case, load_cases
from rag.eval.latency import percentiles
from rag.eval.report import write_report
from rag.eval.run_bm25 import build_index
from rag.eval.run_hybrid import hybrid_index
from rag.eval.run_rerank import CANDIDATES, REPO_ROOT, reranked_search
from rag.models.server import PORT as MODELS_PORT
from rag.rerank.inputs import STAGES
from rag.rerank.store import load_scores

RANKING = "header-header-averaged-cited"
SERVICE_PORT = 8765
"""Not the usual one, so a running service is neither disturbed nor measured."""
SECONDS_TO_START = 300
"""A first run downloads the libraries over there."""


@dataclass(frozen=True)
class Difference:
    case: str
    expected: list[str]
    got: list[str]


def differences(
    expected: Mapping[str, Sequence[str]], got: Mapping[str, Sequence[str]]
) -> list[Difference]:
    return [
        Difference(case, list(ids[:TOP]), list(got.get(case, ())[:TOP]))
        for case, ids in expected.items()
        if list(ids[:TOP]) != list(got.get(case, ())[:TOP])
    ]


@dataclass(frozen=True)
class Measured:
    questions: int
    differences: list[Difference]
    seconds: list[float]
    parts: dict[str, list[float]]
    """Milliseconds of each step inside the service."""
    internal: dict[str, int]
    """Internal passages a client got, by mode."""
    wrong_mode: dict[str, list[str]]
    """Questions answered in another mode than the one expected."""
    seconds_down: list[float]
    seconds_to_return: float | None
    device: str
    most_memory_mib: int

    @property
    def passed(self) -> bool:
        return not (
            self.differences
            or any(self.internal.values())
            or any(self.wrong_mode.values())
            or self.seconds_to_return is None
        )


@dataclass(frozen=True)
class Asked:
    ids: dict[str, list[str]]
    seconds: list[float]
    parts: dict[str, list[float]]
    internal: int
    wrong_mode: list[str]


def ask_all(
    client: httpx.Client, cases: Sequence[Case], key: str, mode: str, internal: set[str]
) -> Asked:
    ids: dict[str, list[str]] = {}
    seconds: list[float] = []
    parts: dict[str, list[float]] = {}
    leaked, wrong = 0, []
    for case in cases:
        headers = {"Authorization": f"Bearer {key}"} if case.audience == "staff" else {}
        start = time.perf_counter()
        response = client.post(
            "/search", json={"question": case.question, "top": 30}, headers=headers
        )
        seconds.append(time.perf_counter() - start)
        answer = response.raise_for_status().json()
        ids[case.id] = [passage["id"] for passage in answer["passages"]]
        if (answer["mode"], answer["profile"]) != (mode, case.audience):
            wrong.append(case.id)
        if case.audience == "client":
            leaked += len(internal & set(ids[case.id]))
        for name, ms in answer["milliseconds"].items():
            parts.setdefault(name, []).append(ms)
    return Asked(ids, seconds, parts, leaked, wrong)


def report(m: Measured) -> str:
    def row(label: str, seconds: Sequence[float]) -> str:
        middle, high = percentiles(seconds)
        return f"| {label} | {middle:,.0f} ms | {high:,.0f} ms |"

    def verdict(good: bool) -> str:
        return "yes" if good else "**no**"

    back = f"{m.seconds_to_return:.0f} s" if m.seconds_to_return is not None else "never"
    lines = [
        f"# The live service: {date.today().isoformat()}",
        "",
        f"**{'Passed' if m.passed else 'Failed'}**. All {m.questions} golden questions over "
        f"HTTP, each as its audience, the models on {m.device} behind an SSH tunnel. Produced by "
        "`make eval-service`.",
        "",
        "| Check | Result | Passed |",
        "|---|---|---|",
        f"| First {TOP} passages as in the committed ranking | "
        f"{m.questions - len(m.differences)} of {m.questions} | {verdict(not m.differences)} |",
        *(
            f"| Internal passages a client got, mode `{mode}` | {n} | {verdict(not n)} |"
            for mode, n in m.internal.items()
        ),
        *(
            f"| Questions not answered in mode `{mode}` | {', '.join(ids) or 'none'} | "
            f"{verdict(not ids)} |"
            for mode, ids in m.wrong_mode.items()
        ),
        f"| Back to `full` after the model server was ready again | {back} | "
        f"{verdict(m.seconds_to_return is not None)} |",
        "",
        "## Time for one question",
        "",
        "| | Median | 95th percentile |",
        "|---|---:|---:|",
        row("as the caller sees it", m.seconds),
        *(row(f"of which: {name}", [ms / 1000 for ms in all_]) for name, all_ in m.parts.items()),
        row("with the models down (BM25)", m.seconds_down),
        "",
        f"The two models took at most {m.most_memory_mib:,} MiB on the card.",
        "",
    ]
    if m.differences:
        lines += ["## Differences", "", "| Question | Committed | Live |", "|---|---|---|"]
        lines += [
            f"| {d.case} | {', '.join(d.expected)} | {', '.join(d.got)} |" for d in m.differences
        ]
        lines.append("")
    return "\n".join(lines)


@contextmanager
def running(module: str, env: Mapping[str, str]) -> Iterator[subprocess.Popen[bytes]]:
    # What it prints is not part of the report.
    process = subprocess.Popen(
        [sys.executable, "-m", module], env={**os.environ, **env}, stdout=sys.stderr
    )
    try:
        yield process
    finally:
        stop(process)


def stop(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(40)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def wait_for(good: Callable[[], bool], what: str, seconds: float) -> float:
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        try:
            if good():
                return time.monotonic() - start
        except httpx.TransportError:
            pass
        time.sleep(0.5)
    raise SystemExit(f"{what} after {seconds:.0f} s. Nothing was written")


def main() -> None:
    if not os.environ.get(HOST_VARIABLE):
        raise SystemExit(f"set {HOST_VARIABLE} to the ssh name of the compute machine, or to local")
    pack = active_pack()
    if pack.embeddings_dir is None or pack.rerank_dir is None:
        raise SystemExit(f"pack {pack.name} needs [embeddings] and [rerank]")
    lexical, chunks = build_index(pack)
    cases, vectors = load_cases(pack.golden_set), load_store(pack.embeddings_dir)
    candidate = CANDIDATES[RANKING]
    index = hybrid_index(STAGES[candidate.stage], lexical, chunks, vectors)
    committed = reranked_search(candidate, index, vectors, load_scores(pack.rerank_dir).scores)
    expected = {c.id: [h.chunk.id for h in committed(c.question, c.audience)] for c in cases}
    internal = {chunk.id for chunk in chunks if chunk.visibility != "public"}

    key, models_url = secrets.token_urlsafe(24), f"http://127.0.0.1:{MODELS_PORT}"
    env = {STAFF_KEY: key, PORT: str(SERVICE_PORT), MODELS_URL: models_url}
    with (
        httpx.Client(base_url=models_url, trust_env=False) as models,
        httpx.Client(
            base_url=f"http://127.0.0.1:{SERVICE_PORT}", timeout=60, trust_env=False
        ) as service,
        running("rag.api", env),
    ):

        def models_ready() -> bool:
            return models.get("/health").status_code == 200

        with running("rag.models", {}):
            wait_for(models_ready, "the model server does not answer", SECONDS_TO_START)
            wait_for(
                lambda: service.get("/health").json()["mode"] == "full",
                "the service does not see the models",
                60,
            )
            full = ask_all(service, cases, key, "full", internal)
            health = models.get("/health").json()
        down = ask_all(service, cases, key, "bm25", internal)
        with running("rag.models", {}):
            wait_for(models_ready, "the model server does not come back", SECONDS_TO_START)
            question = {"question": cases[0].question}
            back = wait_for(
                lambda: service.post("/search", json=question).json()["mode"] == "full",
                "the service does not return to the full ranking",
                60,
            )
    text = report(
        Measured(
            questions=len(cases),
            differences=differences(expected, full.ids),
            seconds=full.seconds,
            parts=full.parts,
            internal={"full": full.internal, "bm25": down.internal},
            wrong_mode={"full": full.wrong_mode, "bm25": down.wrong_mode},
            seconds_down=down.seconds,
            seconds_to_return=back,
            device=health["device"],
            most_memory_mib=health["most_memory_mib"],
        )
    )
    out = REPO_ROOT / "eval" / "reports" / f"{date.today().isoformat()}-service.md"
    write_report(out, text)
    print(text)
    print(out)


if __name__ == "__main__":
    main()
