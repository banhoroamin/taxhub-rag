"""Leaving a model alone for a while after it failed (a *circuit breaker*).

Without it, a machine that is switched off would make every single question wait for the timeout.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from rag.models.remote import InputRefused, ModelError, StillLoading

log = logging.getLogger(__name__)

PAUSE = 30.0
"""Seconds a model is left alone after it failed."""


class Paused:
    """Calls a model unless it failed less than ``PAUSE`` seconds ago. ``None`` means no result."""

    def __init__(self, name: str, clock: Callable[[], float]) -> None:
        self._name, self._clock = name, clock
        self._until = float("-inf")

    def call[T](self, ask: Callable[[], T]) -> T | None:
        if self._clock() < self._until:
            return None
        try:
            return ask()
        except InputRefused as error:
            log.warning("%s refused one text: %s", self._name, error)
        except StillLoading:
            log.info("%s is still loading", self._name)
        except ModelError as error:
            self._until = self._clock() + PAUSE
            log.warning("%s is down, next try in %.0f s: %s", self._name, PAUSE, error)
        return None
