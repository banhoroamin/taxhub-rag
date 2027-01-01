"""The service: a question in, and out come passages or an answer written from them.

``/search`` returns the passages its asker may see, each with the reason for its place, and asserts
nothing. ``/answer`` has a model write claims from the same passages, and returns those that name a
source; the code that decides is :mod:`rag.generate.answer`. ``/documents`` returns a whole
document, so that a cited section can be read where it stands.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from rag.api.auth import NotAllowed, audience_of
from rag.api.documents import Documents
from rag.api.settings import Settings
from rag.generate.answer import Answer, Answerer, Status
from rag.retrieval.live import Found, LiveSearch, Mode
from rag.retrieval.rerank import DEPTH, RerankedHit

log = logging.getLogger(__name__)

TOP = 6
"""Passages returned unless the caller wants more: six reranked ones hold almost as many of the
expected paragraphs as the app's twelve (ADR 0015)."""
LONGEST_QUESTION = 4000
"""Characters. Question and passage together must fit the reranker's 8,192 tokens."""


class Asked(BaseModel):
    # An unknown field is an error: {"profile": "staff"} must not look as if it had worked.
    model_config = ConfigDict(extra="forbid", strict=True)

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST_QUESTION)
    ]


class Question(Asked):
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
    document: str
    """The id to ask ``/documents`` for."""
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


class StandingClaim(BaseModel):
    text: str
    sources: list[str]
    """Ids of ``passages``, at least one. That one exists does not prove the claim."""


class WrittenAnswer(BaseModel):
    profile: str
    mode: Mode
    status: Status
    """``answered``: the claims are the answer. ``refused``: the passages do not hold it, a person
    takes over. ``passages``: no model wrote anything, here is what was found."""
    claims: list[StandingClaim]
    invented: list[str]
    """Sources the model named and did not have. Shown on purpose."""
    removed: int
    """Claims left out: no valid source, or the model said itself that the passages do not
    answer."""
    left_out: list[str]
    """Passages the model did not read, because all together were too long."""
    model: str | None
    passages: list[Passage]
    milliseconds: dict[str, float]


class Section(BaseModel):
    id: str
    citation: str
    heading: str | None
    text: str
    url: str | None


class WholeDocument(BaseModel):
    id: str
    work: str
    title: str
    tier: str
    version: str | None
    sections: list[Section]
    """Those its asker may see, in their order. Nothing says whether there are others."""


class Health(BaseModel):
    mode: Mode
    parts: dict[str, bool]


def create_app(
    search: LiveSearch, answerer: Answerer, documents: Documents, settings: Settings
) -> FastAPI:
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

    def profile_of(authorization: str | None) -> str:
        try:
            return audience_of(authorization, settings.staff_key)
        except NotAllowed:
            raise HTTPException(
                401, "unknown key", headers={"WWW-Authenticate": "Bearer"}
            ) from None

    # Plain functions, not `async`: FastAPI runs them in threads, so a question that waits for a
    # model does not block the others.
    @app.post("/search")
    def find(body: Question, authorization: Annotated[str | None, Header()] = None) -> SearchAnswer:
        profile = profile_of(authorization)
        found = search.search(body.question, profile)
        hits = found.hits[: body.top]
        _write_down(profile, found, hits)
        return SearchAnswer(
            profile=profile,
            mode=found.mode,
            passages=[_passage(hit) for hit in hits],
            milliseconds=found.milliseconds,
        )

    @app.post("/answer")
    def answer(body: Asked, authorization: Annotated[str | None, Header()] = None) -> WrittenAnswer:
        profile = profile_of(authorization)
        found = search.search(body.question, profile)
        hits = found.hits[:TOP]
        written = answerer.answer(body.question, [hit.chunk for hit in hits])
        _write_down(profile, found, hits, written)
        return WrittenAnswer(
            profile=profile,
            mode=found.mode,
            status=written.status,
            claims=[StandingClaim(text=c.text, sources=list(c.sources)) for c in written.claims],
            invented=list(written.invented),
            removed=written.removed,
            left_out=list(written.left_out),
            model=written.model,
            passages=[_passage(hit) for hit in hits],
            milliseconds={**found.milliseconds, "write": written.milliseconds},
        )

    @app.get("/documents/{document_id}")
    def document(
        document_id: str, authorization: Annotated[str | None, Header()] = None
    ) -> WholeDocument:
        sections = documents.sections(document_id, profile_of(authorization))
        if not sections:
            raise HTTPException(404, "no such document")
        first = sections[0]
        return WholeDocument(
            id=first.document_id,
            work=first.work,
            title=first.title,
            tier=first.tier,
            version=first.version,
            sections=[
                Section(id=c.id, citation=c.citation, heading=c.heading, text=c.text, url=c.url)
                for c in sections
            ],
        )

    @app.get("/health")
    def health() -> Health:
        """Always 200 while the service runs: with BM25 alone it still finds passages."""
        parts = {**search.state(), "writer": answerer.ready()}
        mode: Mode = "bm25"
        if parts["vector_store"] and parts["embedder"]:
            mode = "full" if parts["reranker"] else "hybrid"
        return Health(mode=mode, parts=parts)

    return app


def _write_down(
    profile: str, found: Found, hits: list[RerankedHit], written: Answer | None = None
) -> None:
    """Never the question, nor an answer: both may hold a client's name and affairs. An invented
    source is the model's own text, so only their number is written."""
    times = " ".join(f"{name}={ms}" for name, ms in found.milliseconds.items())
    ids = ",".join(hit.chunk.id for hit in hits)
    log.info("profile=%s mode=%s %s passages=%s", profile, found.mode, times, ids)
    if written is not None:
        log.info(
            "status=%s model=%s write=%s claims=%d removed=%d invented=%d left_out=%d",
            written.status,
            written.model,
            written.milliseconds,
            len(written.claims),
            written.removed,
            len(written.invented),
            len(written.left_out),
        )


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
    return Passage(**fields, document=chunk.document_id, why=why)
