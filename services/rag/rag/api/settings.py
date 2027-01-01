"""What can be set from outside, read once when the service starts.

A wrong value stops the service with the name of the setting, instead of failing at the first
question. A key is never printed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

MODELS_URL = "TAXHUB_MODELS_URL"
STAFF_KEY = "TAXHUB_STAFF_KEY"
PORT = "TAXHUB_PORT"
WRITER = "TAXHUB_WRITER"
WRITER_MODEL = "TAXHUB_WRITER_MODEL"
WRITER_URL = "TAXHUB_WRITER_URL"
WRITER_KEY = "TAXHUB_WRITER_KEY"

WRITERS = ("ollama", "anthropic", "openai")
LOCAL_MODEL = "qwen3.5:9B"
LOCAL_URL = "http://127.0.0.1:8078"
"""Ollama at this end of the tunnel (``make models``)."""

SHORTEST_KEY = 16
THIS_MACHINE = ("127.0.0.1", "localhost", "::1")


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class WriterSettings:
    """Which language model writes the answers. Local unless another one is named: a question never
    leaves the house because a key happens to be set."""

    provider: str = "ollama"
    model: str = LOCAL_MODEL
    url: str | None = LOCAL_URL
    """``None`` for Anthropic, whose library knows its address."""
    key: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Settings:
    models_url: str
    """Where the model server answers. By default this end of the tunnel (``make models``)."""
    staff_key: str | None = field(repr=False)
    """Whoever sends it is staff. ``None``: nobody is."""
    port: int
    writer: WriterSettings = WriterSettings()


def load_settings(env: Mapping[str, str]) -> Settings:
    return Settings(
        models_url=_address(MODELS_URL, env.get(MODELS_URL) or "http://127.0.0.1:8077"),
        staff_key=_staff_key(env.get(STAFF_KEY)),
        port=_port(env.get(PORT) or "8000"),
        writer=_writer(env),
    )


def _writer(env: Mapping[str, str]) -> WriterSettings:
    provider = env.get(WRITER) or "ollama"
    model, url, key = (env.get(name) or None for name in (WRITER_MODEL, WRITER_URL, WRITER_KEY))
    if provider not in WRITERS:
        raise SettingsError(f"{WRITER} must be one of {', '.join(WRITERS)}")
    if key and not re.fullmatch(r"[!-~]+", key):
        raise SettingsError(f"{WRITER_KEY} must be plain characters without spaces")
    if provider == "ollama":
        return WriterSettings(
            provider, model or LOCAL_MODEL, _address(WRITER_URL, url or LOCAL_URL)
        )
    if not model:
        raise SettingsError(f"{WRITER}={provider} needs {WRITER_MODEL}")
    if provider == "anthropic":
        if url:
            raise SettingsError(f"{WRITER_URL} is not used with {WRITER}=anthropic")
        if not key:
            raise SettingsError(f"{WRITER}=anthropic needs {WRITER_KEY}")
        return WriterSettings(provider, model, None, key)
    if not url:
        raise SettingsError(f"{WRITER}=openai needs {WRITER_URL}, for example https://…/v1")
    if not key and urlsplit(_address(WRITER_URL, url)).hostname not in THIS_MACHINE:
        raise SettingsError(f"{WRITER_URL}: another machine needs {WRITER_KEY}")
    return WriterSettings(provider, model, _address(WRITER_URL, url), key)


def _address(name: str, raw: str) -> str:
    url = urlsplit(raw)
    if url.scheme not in ("http", "https") or not url.hostname:
        raise SettingsError(f"{name} must be an address like http://127.0.0.1:8077")
    # Questions are client data: they may not cross a network unencrypted (ADR 0012).
    if url.scheme == "http" and url.hostname not in THIS_MACHINE:
        raise SettingsError(f"{name}: another machine needs https, or an SSH tunnel to it")
    return raw


def _staff_key(raw: str | None) -> str | None:
    if not raw:
        return None
    if len(raw) < SHORTEST_KEY or not re.fullmatch(r"[!-~]+", raw):
        raise SettingsError(
            f"{STAFF_KEY} needs at least {SHORTEST_KEY} plain characters without spaces"
        )
    return raw


def _port(raw: str) -> int:
    if not re.fullmatch(r"[0-9]{1,5}", raw) or not 1 <= int(raw) <= 65535:
        raise SettingsError(f"{PORT} must be a number from 1 to 65535")
    return int(raw)
