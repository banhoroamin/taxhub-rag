"""Start the service on this machine: ``python -m rag.api`` (``make service``)."""

from __future__ import annotations

import logging
import os

import uvicorn

from rag.api.app import create_app
from rag.api.settings import SettingsError, WriterSettings, load_settings
from rag.domain import SERVICE_ROOT, active_pack
from rag.generate.answer import Answerer
from rag.models.remote import RemoteEmbedder, RemoteReranker, connect
from rag.models.writer import AnthropicWriter, OllamaWriter, OpenAIWriter, Writer
from rag.retrieval.live import load_search

CHROMA_DIR = SERVICE_ROOT / ".cache" / "chroma"


def writer_from(settings: WriterSettings) -> Writer:
    if settings.provider == "anthropic":
        assert settings.key is not None
        return AnthropicWriter(settings.model, settings.key)
    assert settings.url is not None
    if settings.provider == "openai":
        return OpenAIWriter(settings.url, settings.model, settings.key)
    return OllamaWriter(settings.url, settings.model)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        settings = load_settings(os.environ)
    except SettingsError as error:
        raise SystemExit(str(error)) from None
    pack = active_pack()
    if pack.answer_prompt is None:
        raise SystemExit(f"pack {pack.name} has no [answer]")
    client = connect(settings.models_url)
    search = load_search(pack, RemoteEmbedder(client), RemoteReranker(client), CHROMA_DIR)
    writer = writer_from(settings.writer)
    logging.info("answers are written by %s", writer.name)
    # Only this machine can reach it. Opening it to others is a decision of Phase 6.
    # No access log: the service writes its own line per question, with the mode and the times.
    app = create_app(search, Answerer(writer, pack.answer_prompt), settings)
    uvicorn.run(app, host="127.0.0.1", port=settings.port, access_log=False)


if __name__ == "__main__":
    main()
