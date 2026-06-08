"""Ollama chat adapter: wraps the ollama client behind LLMProvider."""

import json
import time
from typing import Any

import ollama
import structlog

log = structlog.get_logger(__name__)


class OllamaLLMAdapter:
    """LLMProvider implementation backed by a local Ollama instance."""

    def __init__(self, *, host: str, model: str) -> None:
        self._model = model
        self._client = ollama.Client(host=host)

    @property
    def model_name(self) -> str:
        return self._model

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        """Send a chat completion request.

        When schema is provided the model is instructed to return JSON and the
        response is parsed; an invalid JSON response raises ValueError so the
        caller can retry with the error fed back into the next prompt.
        """
        start = time.monotonic()
        messages = [{"role": "user", "content": prompt}]
        if schema is not None:
            messages[0]["content"] = f"{prompt}\n\nRespond with valid JSON only, no explanation."

        log.debug("llm.start", model=self._model, prompt_len=len(prompt))
        try:
            # format="json" prevents llama-family models from wrapping output
            # in markdown fences, which breaks json.loads at column 0.
            if schema is not None:
                response = self._client.chat(model=self._model, messages=messages, format="json")
            else:
                response = self._client.chat(model=self._model, messages=messages)
            content: str = response["message"]["content"]
            elapsed = time.monotonic() - start
            log.debug("llm.done", model=self._model, elapsed_s=round(elapsed, 3))
        except Exception:
            log.exception("llm.error", model=self._model)
            raise

        if schema is None:
            return content or ""

        if not content:
            raise ValueError(f"Empty response from model {self._model!r}")

        try:
            return json.loads(content)  # type: ignore[no-any-return]
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON parse failed for model {self._model!r}: {exc}") from exc
