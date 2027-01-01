"""Start the service on this machine: ``python -m rag.api`` (``make service``)."""

from __future__ import annotations

import logging
import os

import uvicorn

from rag.api.app import create_app
from rag.api.settings import SettingsError, load_settings
from rag.domain import SERVICE_ROOT, active_pack
from rag.models.remote import RemoteEmbedder, RemoteReranker, connect
from rag.retrieval.live import load_search

CHROMA_DIR = SERVICE_ROOT / ".cache" / "chroma"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        settings = load_settings(os.environ)
    except SettingsError as error:
        raise SystemExit(str(error)) from None
    client = connect(settings.models_url)
    search = load_search(active_pack(), RemoteEmbedder(client), RemoteReranker(client), CHROMA_DIR)
    # Only this machine can reach it. Opening it to others is a decision of Phase 6.
    # No access log: the service writes its own line per question, with the mode and the times.
    app = create_app(search, settings)
    uvicorn.run(app, host="127.0.0.1", port=settings.port, access_log=False)


if __name__ == "__main__":
    main()
