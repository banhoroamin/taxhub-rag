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

SHORTEST_KEY = 16
THIS_MACHINE = ("127.0.0.1", "localhost", "::1")


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    models_url: str
    """Where the model server answers. By default this end of the tunnel (``make models``)."""
    staff_key: str | None = field(repr=False)
    """Whoever sends it is staff. ``None``: nobody is."""
    port: int


def load_settings(env: Mapping[str, str]) -> Settings:
    return Settings(
        models_url=_models_url(env.get(MODELS_URL) or "http://127.0.0.1:8077"),
        staff_key=_staff_key(env.get(STAFF_KEY)),
        port=_port(env.get(PORT) or "8000"),
    )


def _models_url(raw: str) -> str:
    url = urlsplit(raw)
    if url.scheme not in ("http", "https") or not url.hostname:
        raise SettingsError(f"{MODELS_URL} must be an address like http://127.0.0.1:8077")
    # Questions are client data: they may not cross a network unencrypted (ADR 0012).
    if url.scheme == "http" and url.hostname not in THIS_MACHINE:
        raise SettingsError(f"{MODELS_URL}: another machine needs https, or an SSH tunnel to it")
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
