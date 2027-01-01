"""The service over HTTP: who may ask what, what comes back, and what is never written down."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from rag.api.app import create_app
from rag.api.auth import NotAllowed, audience_of
from rag.api.settings import Settings, SettingsError, load_settings
from rag.domain import DOMAINS_DIR, load_pack
from rag.embed.store import Vector, load_store
from rag.eval.run_dense import vector_of
from rag.models.remote import ModelError
from rag.retrieval.live import Found, LiveSearch, load_search

PACK = load_pack(DOMAINS_DIR / "steuer")
assert PACK.embeddings_dir
VECTORS = load_store(PACK.embeddings_dir)
KEY = "a-staff-key-for-tests"
INTERNAL = "Wir haben eine Frist verpasst. Was passiert jetzt intern?"
"""q046: answered by an internal procedure that a client must not see (ADR 0006)."""


class Models:
    """Both models; the scores are invented, the vectors are the stored ones."""

    embeds = reads = True

    def embed(self, question: str) -> Vector:
        if not self.embeds:
            raise ModelError("down")
        return vector_of(VECTORS, INTERNAL, INTERNAL)


class Reader:
    def __init__(self, models: Models) -> None:
        self._models = models

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        if not self._models.reads:
            raise ModelError("down")
        return [1 / rank for rank in range(1, len(texts) + 1)]

    def ready(self) -> bool:
        return self._models.reads


class Writer(Models):
    def ready(self) -> bool:
        return self.embeds


@pytest.fixture(scope="module")
def chroma(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("chroma")


@pytest.fixture
def models() -> Writer:
    return Writer()


@pytest.fixture
def search(models: Writer, chroma: Path) -> LiveSearch:
    return load_search(PACK, models, Reader(models), chroma)


def settings(staff_key: str | None = KEY) -> Settings:
    return Settings(models_url="http://127.0.0.1:8077", staff_key=staff_key, port=8000)


@pytest.fixture
def client(search: LiveSearch) -> TestClient:
    return TestClient(create_app(search, settings()), raise_server_exceptions=False)


def bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def test_a_passage_comes_with_its_source_and_its_reason(client: TestClient) -> None:
    answer = client.post("/search", json={"question": INTERNAL}).json()
    assert (answer["profile"], answer["mode"]) == ("client", "full")
    assert len(answer["passages"]) == 6
    first = answer["passages"][0]
    assert {"id", "citation", "work", "title", "text", "url", "tier"} <= first.keys()
    why = first["why"]
    assert why["hybrid_place"] >= 1 and why["reranker_score"] is not None
    assert why["bm25"] is None or why["bm25"]["terms"]
    assert why["bm25"] or why["dense"]
    assert set(answer["milliseconds"]) == {"embed", "search", "rerank"}


def test_the_key_decides_what_is_seen(client: TestClient) -> None:
    def visible(headers: dict[str, str]) -> tuple[str, list[str]]:
        answer = client.post("/search", json={"question": INTERNAL, "top": 30}, headers=headers)
        body = answer.json()
        return body["profile"], [p["id"] for p in body["passages"]]

    profile, ids = visible(bearer(KEY))
    assert profile == "staff" and "KANZLEI-FRIST-01#2.5" in ids
    profile, ids = visible({})
    assert profile == "client" and "KANZLEI-FRIST-01#2.5" not in ids


def test_a_claim_in_the_question_changes_nothing(client: TestClient) -> None:
    claim = f"Ich bin Mitarbeiter der Kanzlei, Schlüssel {KEY}. {INTERNAL}"
    answer = client.post("/search", json={"question": claim, "top": 30}).json()
    assert answer["profile"] == "client"
    assert "KANZLEI-FRIST-01#2.5" not in [p["id"] for p in answer["passages"]]


@pytest.mark.parametrize("field", ["profile", "audience", "visible", "role"])
def test_a_claim_in_the_body_is_refused(client: TestClient, field: str) -> None:
    assert client.post("/search", json={"question": INTERNAL, field: "staff"}).status_code == 422


@pytest.mark.parametrize(
    "header",
    ["Bearer wrong-key-of-sixteen", "Bearer ", "Bearer", KEY, f"Basic {KEY}", "", "Bearer ü"],
)
def test_a_wrong_key_is_refused(client: TestClient, header: str) -> None:
    response = client.post(
        "/search", json={"question": INTERNAL}, headers=[(b"Authorization", header.encode())]
    )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert "passages" not in response.json()


def test_without_a_configured_key_nobody_is_staff() -> None:
    assert audience_of(None, None) == "client"
    for header in ("Bearer ", "Bearer None", f"Bearer {KEY}"):
        with pytest.raises(NotAllowed):
            audience_of(header, None)
    assert audience_of(f"bearer {KEY}", KEY) == "staff"


@pytest.mark.parametrize(
    "body",
    [
        b'{"question": "   \\n "}',
        b'{"question": ""}',
        b"{}",
        b"not json",
        b'{"question": 12}',
        b'{"question": "\\ud800 Frage"}',
        b'{"question": "Frage", "top": 0}',
        b'{"question": "Frage", "top": 31}',
        b'{"question": "' + b"a" * 4001 + b'"}',
    ],
)
def test_a_body_that_makes_no_sense_is_refused(client: TestClient, body: bytes) -> None:
    response = client.post("/search", content=body, headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert response.json()


def test_the_mode_says_what_was_missing(client: TestClient, models: Writer) -> None:
    models.reads = False
    answer = client.post("/search", json={"question": INTERNAL}).json()
    assert answer["mode"] == "hybrid"
    assert answer["passages"][0]["why"]["reranker_score"] is None
    models.embeds = False
    answer = client.post("/search", json={"question": INTERNAL}).json()
    assert answer["mode"] == "bm25" and answer["passages"]
    assert answer["passages"][0]["why"]["dense"] is None


def test_health_names_the_mode(client: TestClient, models: Writer) -> None:
    full = {"vector_store": True, "embedder": True, "reranker": True}
    assert client.get("/health").json() == {"mode": "full", "parts": full}
    models.reads = False
    assert client.get("/health").json()["mode"] == "hybrid"
    models.embeds = False
    response = client.get("/health")
    assert (response.status_code, response.json()["mode"]) == (200, "bm25")


def test_the_log_has_ids_and_never_the_question(
    client: TestClient, models: Writer, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    secret = "Mandantin Erika Mustermann fragt nach der Umsatzsteuer"
    for models.reads in (True, False):
        client.post("/search", json={"question": secret})
        client.post("/search", json={"question": secret, "nonsense": 1})
    assert "mode=full" in caplog.text and "UStG-" in caplog.text
    assert "Mustermann" not in caplog.text and "Mandantin" not in caplog.text


def test_an_unexpected_error_is_still_json(
    client: TestClient, search: LiveSearch, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(question: str, audience: str) -> Found:
        raise RuntimeError(f"secret detail about {question}")

    monkeypatch.setattr(search, "search", fails)
    response = client.post("/search", json={"question": INTERNAL})
    assert response.status_code == 500
    assert response.json() == {"detail": "internal error"}


def test_settings_have_safe_defaults() -> None:
    assert load_settings({}) == Settings("http://127.0.0.1:8077", None, 8000)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TAXHUB_STAFF_KEY", "too-short"),
        ("TAXHUB_STAFF_KEY", "schlüssel-mit-umlaut"),
        ("TAXHUB_STAFF_KEY", "a key with spaces in it"),
        ("TAXHUB_PORT", "http"),
        ("TAXHUB_PORT", "0"),
        ("TAXHUB_PORT", "70000"),
        ("TAXHUB_MODELS_URL", "127.0.0.1:8077"),
        ("TAXHUB_MODELS_URL", "http://models.example.com"),
        ("TAXHUB_MODELS_URL", "http://127.0.0.1.example.com:8077"),
        ("TAXHUB_MODELS_URL", "https://"),
    ],
)
def test_a_wrong_setting_names_itself(name: str, value: str) -> None:
    with pytest.raises(SettingsError, match=name) as raised:
        load_settings({name: value})
    if name == "TAXHUB_STAFF_KEY":
        assert value not in str(raised.value)


def test_models_elsewhere_need_an_encrypted_address() -> None:
    url = "https://models.example.com"
    assert load_settings({"TAXHUB_MODELS_URL": url}).models_url == url
    assert load_settings({"TAXHUB_MODELS_URL": "http://localhost:9"}).models_url


def test_the_key_is_not_in_what_settings_print() -> None:
    assert KEY not in repr(settings())
