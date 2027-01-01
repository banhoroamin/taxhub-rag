"""The service: a question in, the passages its asker may see out, each with the reason.

It asserts nothing. Writing an answer from the passages is the next step of Phase 3.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from rag.api.auth import NotAllowed, audience_of
from rag.api.settings import Settings
from rag.retrieval.live import Found, LiveSearch, Mode
from rag.retrieval.rerank import DEPTH, RerankedHit

log = logging.getLogger(__name__)

TOP = 6
"""Passages returned unless the caller wants more: six reranked ones hold almost as many of the
expected paragraphs as the app's twelve (ADR 0015)."""
LONGEST_QUESTION = 4000
"""Characters. Question and passage together must fit the reranker's 8,192 tokens."""


class Question(BaseModel):
    # An unknown field is an error: {"profile": "staff"} must not look as if it had worked.
    model_config = ConfigDict(extra="forbid", strict=True)

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST_QUESTION)
    ]
    top: Annotated[int, Field(ge=1, le=DEPTH)] = TOP


class Words(BaseModel):
    rank: int
    score: float
    terms: dict[str, float]
    """Points per matched word."""


class Meaning(BaseModel):
    rank: int
    similarity: float


class Why(BaseModel):
    """Why the passage has its place: what each way of searching said about it."""

    matches_reference: bool
    """First because the question names this paragraph."""
    hybrid_place: int
    """Before the reranker; in ``bm25`` mode, BM25's own."""
    reranker_score: float | None
    bm25: Words | None
    dense: Meaning | None


class Passage(BaseModel):
    id: str
    citation: str
    work: str
    title: str
    tier: str
    version: str | None
    url: str | None
    text: str
    why: Why


class SearchAnswer(BaseModel):
    profile: str
    mode: Mode
    passages: list[Passage]
    milliseconds: dict[str, float]


class Health(BaseModel):
    mode: Mode
    parts: dict[str, bool]


def create_app(search: LiveSearch, settings: Settings) -> FastAPI:
    app = FastAPI(title="RAG service")

    @app.exception_handler(RequestValidationError)
    def refused(_: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI's own answer repeats the input, which may not even be writable as JSON.
        problems = [
            {"where": [str(part) for part in e["loc"]], "problem": e["msg"]} for e in error.errors()
        ]
        return JSONResponse({"detail": problems}, status_code=422)

    @app.exception_handler(Exception)
    def failed(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": "internal error"}, status_code=500)

    # Plain functions, not `async`: FastAPI runs them in threads, so a question that waits for a
    # model does not block the others.
    @app.post("/search")
    def find(body: Question, authorization: Annotated[str | None, Header()] = None) -> SearchAnswer:
        try:
            profile = audience_of(authorization, settings.staff_key)
        except NotAllowed:
            raise HTTPException(
                401, "unknown key", headers={"WWW-Authenticate": "Bearer"}
            ) from None
        found = search.search(body.question, profile)
        hits = found.hits[: body.top]
        _write_down(profile, found, hits)
        return SearchAnswer(
            profile=profile,
            mode=found.mode,
            passages=[_passage(hit) for hit in hits],
            milliseconds=found.milliseconds,
        )

    @app.get("/health")
    def health() -> Health:
        """Always 200 while the service runs: with BM25 alone it still answers."""
        parts = search.state()
        mode: Mode = "bm25"
        if parts["vector_store"] and parts["embedder"]:
            mode = "full" if parts["reranker"] else "hybrid"
        return Health(mode=mode, parts=parts)

    return app


def _write_down(profile: str, found: Found, hits: list[RerankedHit]) -> None:
    """Never the question: it may hold a client's name and affairs."""
    times = " ".join(f"{name}={ms}" for name, ms in found.milliseconds.items())
    ids = ",".join(hit.chunk.id for hit in hits)
    log.info("profile=%s mode=%s %s passages=%s", profile, found.mode, times, ids)


def _passage(hit: RerankedHit) -> Passage:
    chunk, lexical, dense = hit.chunk, hit.hybrid.lexical, hit.hybrid.dense
    fields: dict[str, Any] = {
        name: getattr(chunk, name)
        for name in ("id", "citation", "work", "title", "tier", "version", "url", "text")
    }
    why = Why(
        matches_reference=hit.matches_reference,
        hybrid_place=hit.place,
        reranker_score=hit.score,
        bm25=Words(rank=lexical.rank, score=lexical.hit.score, terms=dict(lexical.hit.terms))
        if lexical
        else None,
        dense=Meaning(rank=dense.rank, similarity=dense.hit.score) if dense else None,
    )
    return Passage(**fields, why=why)
