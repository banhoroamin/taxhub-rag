"""The language model that writes, behind one interface, and the three ways to reach one.

The rest of the service only knows :class:`Writer`: instructions, a question and a JSON schema in,
an object out. What differs between providers stays in here: how a schema is asked for, how an
answer that stopped half way is recognised, what a text that is too long looks like.

Two things are the same for all of them. An answer that is not complete counts as none. And an error
never repeats the question or the key.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass
from typing import Any, Protocol

import anthropic
import httpx

from rag.models.remote import CONNECT_SECONDS, InputRefused, ModelError, StillLoading

log = logging.getLogger(__name__)

WRITE_SECONDS = 45.0
"""An answer took 2 to 13 seconds on the compute machine."""
LOAD_SECONDS = 300.0
"""Loading took 115 seconds on 2027-01-02, on a card that already held both models of the search."""
KEEP_LOADED = "30m"
"""How long Ollama keeps an unused model. Its own default is 5 minutes, and then the next question
would find nobody to answer it. Forever would block the card for other programs."""
CONTEXT = 8192
"""Tokens a local model reads and writes in all. More would push it off the graphics card."""
LONGEST_ANSWER = 1000
"""Tokens of a local answer. One that reaches this has lost its way."""
LONGEST_HOSTED_ANSWER = 8000
"""More, because a hosted model's thinking counts too."""
ANTHROPIC = "https://api.anthropic.com"


@dataclass(frozen=True)
class Reply:
    data: dict[str, Any]
    model: str
    """As the provider names it."""
    tokens_read: int
    tokens_written: int


class Writer(Protocol):
    @property
    def name(self) -> str:
        """Provider and model."""
        ...

    def complete(self, system: str, question: str, schema: dict[str, Any]) -> Reply:
        """Raises :class:`InputRefused` if the text is too long, :class:`ModelError` otherwise."""
        ...

    def ready(self) -> bool: ...


class OllamaWriter:
    """A local model. Ollama's own interface, because the size of the context must be set."""

    def __init__(self, url: str, model: str) -> None:
        self.name = f"ollama/{model}"
        self._model, self._client = model, _client(url)

    def complete(self, system: str, question: str, schema: dict[str, Any]) -> Reply:
        body = {
            "model": self._model,
            "messages": _messages(system, question),
            "format": schema,
            "options": {
                "temperature": 0,
                "seed": 1,
                "num_ctx": CONTEXT,
                "num_predict": LONGEST_ANSWER,
            },
            # By default Ollama cuts the start of a text that is too long, instructions included,
            # and answers as if nothing had happened.
            "truncate": False,
            "think": False,
            "stream": False,
            "keep_alive": KEEP_LOADED,
        }
        answer = _post(self._client, "/api/chat", body, too_long="context size")
        read = _count(answer.get("prompt_eval_count"))
        if answer.get("done_reason") != "stop":
            # Ollama refuses a text that fills the context, not one that leaves no room to write.
            if read + LONGEST_ANSWER > CONTEXT:
                raise InputRefused("the text leaves no room for the answer")
            raise ModelError("the answer is not complete")
        return Reply(
            _object(_at(answer, "message", "content")),
            self.name,
            read,
            _count(answer.get("eval_count")),
        )

    def ready(self) -> bool:
        try:
            response = self._client.get("/api/tags", timeout=CONNECT_SECONDS)
            models = response.json()["models"] if response.status_code == 200 else []
            return self._model in [model["name"] for model in models]
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return False

    def loaded(self) -> bool:
        """In memory, with the context it will be asked for. With another one Ollama would load it
        again first."""
        try:
            response = self._client.get("/api/ps", timeout=CONNECT_SECONDS)
            running = response.json()["models"]
            return any(
                model["name"] == self._model and model.get("context_length", CONTEXT) == CONTEXT
                for model in running
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise ModelError(f"/api/ps: no answer ({type(error).__name__})") from None

    def load(self) -> None:
        """Waits until the model is in memory. A chat without messages does nothing else."""
        body = {
            "model": self._model,
            "messages": [],
            "options": {"num_ctx": CONTEXT},
            "keep_alive": KEEP_LOADED,
            "stream": False,
        }
        patient = httpx.Timeout(LOAD_SECONDS, connect=CONNECT_SECONDS)
        _post(self._client, "/api/chat", body, too_long="context size", timeout=patient)


class LoadedFirst:
    """A local model for a service people wait for.

    Ollama stops loading when the one who asked hangs up. A question that waits 45 seconds for a
    model that needs 115 is therefore worse than useless: no later one would find it loaded either.
    So loading happens in a thread of its own, and a question meanwhile is told at once.
    """

    def __init__(self, writer: OllamaWriter) -> None:
        self.name = writer.name
        self._writer = writer
        self._lock = threading.Lock()
        """Held while loading: one thread at a time."""

    def complete(self, system: str, question: str, schema: dict[str, Any]) -> Reply:
        if not self._writer.loaded():
            self.start_loading()
            raise StillLoading("the model is being loaded")
        return self._writer.complete(system, question, schema)

    def start_loading(self) -> None:
        if self._lock.acquire(blocking=False):
            threading.Thread(target=self._load, daemon=True).start()

    def _load(self) -> None:
        try:
            log.info("loading %s", self.name)
            self._writer.load()
            log.info("%s is loaded", self.name)
        except ModelError as error:
            log.warning("%s was not loaded: %s", self.name, error)
        finally:
            self._lock.release()

    def ready(self) -> bool:
        try:
            return self._writer.loaded()
        except ModelError:
            return False


class OpenAIWriter:
    """Any server that speaks the format of OpenAI's chat completions, hosted or local.

    Neither a temperature nor a limit for the answer is sent: servers disagree about both. The
    timeout is the limit.
    """

    def __init__(self, url: str, model: str, key: str | None) -> None:
        self.name = f"openai/{model}"
        self._model, self._client = model, _client(url, key)

    def complete(self, system: str, question: str, schema: dict[str, Any]) -> Reply:
        form = {"name": "answer", "strict": True, "schema": schema}
        body = {
            "model": self._model,
            "messages": _messages(system, question),
            "response_format": {"type": "json_schema", "json_schema": form},
        }
        answer = _post(self._client, "/chat/completions", body, too_long="context_length_exceeded")
        if _at(answer, "choices", 0, "finish_reason") != "stop":
            raise ModelError("the answer is not complete")
        usage = answer.get("usage") or {}
        return Reply(
            _object(_at(answer, "choices", 0, "message", "content")),
            self.name,
            _count(usage.get("prompt_tokens")),
            _count(usage.get("completion_tokens")),
        )

    def ready(self) -> bool:
        try:
            return self._client.get("/models", timeout=CONNECT_SECONDS).status_code == 200
        except httpx.HTTPError:
            return False


class AnthropicWriter:
    """Claude, through Anthropic's own library. A question it declines counts as no answer."""

    def __init__(self, model: str, key: str, url: str = ANTHROPIC) -> None:
        self.name = f"anthropic/{model}"
        self._model = model
        # The address is given, so that no environment variable can send questions elsewhere.
        self._client = anthropic.Anthropic(
            api_key=key, base_url=url, timeout=WRITE_SECONDS, max_retries=1
        )

    def complete(self, system: str, question: str, schema: dict[str, Any]) -> Reply:
        try:
            message = self._client.messages.create(
                model=self._model,
                max_tokens=LONGEST_HOSTED_ANSWER,
                system=system,
                messages=[{"role": "user", "content": question}],
                output_config={"format": {"type": "json_schema", "schema": schema}},
            )
        except anthropic.APIStatusError as error:
            raise ModelError(f"status {error.status_code}") from None
        except anthropic.APIError as error:
            raise ModelError(f"no answer ({type(error).__name__})") from None
        if message.stop_reason != "end_turn":
            raise ModelError(f"the answer is not complete ({message.stop_reason})")
        texts = [block.text for block in message.content if block.type == "text"]
        return Reply(
            _object(texts[-1] if texts else None),
            self.name,
            message.usage.input_tokens,
            message.usage.output_tokens,
        )

    def ready(self) -> bool:
        try:
            self._client.with_options(timeout=CONNECT_SECONDS, max_retries=0).models.retrieve(
                self._model
            )
        except anthropic.APIError:
            return False
        return True


def _client(url: str, key: str | None = None) -> httpx.Client:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    timeout = httpx.Timeout(WRITE_SECONDS, connect=CONNECT_SECONDS)
    return httpx.Client(base_url=url, headers=headers, timeout=timeout, trust_env=False)


def _messages(system: str, question: str) -> list[dict[str, str]]:
    return [{"role": "system", "content": system}, {"role": "user", "content": question}]


def _post(
    client: httpx.Client,
    path: str,
    body: dict[str, Any],
    too_long: str,
    timeout: httpx.Timeout | None = None,
) -> dict[str, Any]:
    """``too_long``: words in a refusal (status 400) that say the text does not fit."""
    try:
        response = client.post(path, json=body, timeout=timeout or client.timeout)
        if response.status_code == 400 and too_long in response.text:
            raise InputRefused("the text is longer than the model reads")
        # The provider's own words stay out: they might repeat the question.
        if response.status_code != 200:
            raise ModelError(f"{path}: status {response.status_code}")
        answer = response.json()
    except httpx.HTTPError as error:
        raise ModelError(f"{path}: no answer ({type(error).__name__})") from None
    except ValueError:
        raise ModelError(f"{path}: the answer is not JSON") from None
    if not isinstance(answer, dict):
        raise ModelError(f"{path}: the answer has another form")
    return answer


def _at(answer: Any, *path: str | int) -> Any:
    for step in path:
        try:
            answer = answer[step]
        except (KeyError, IndexError, TypeError):
            raise ModelError("the answer has another form") from None
    return answer


def _object(text: Any) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        raise ModelError("the model did not write JSON") from None
    if not isinstance(data, dict):
        raise ModelError("the model did not write an object")
    return data


def _count(raw: Any) -> int:
    return raw if isinstance(raw, int) else 0
