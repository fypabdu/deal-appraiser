"""OpenAI chat adapter: wraps the OpenAI SDK behind LLMProvider."""

import json
import time
from typing import Any

import structlog
from openai import OpenAI

log = structlog.get_logger(__name__)


class OpenAILLMAdapter:
    """LLMProvider implementation backed by the OpenAI API."""

    def __init__(self, *, api_key: str, model: str) -> None:
        self._model = model
        self._client = OpenAI(api_key=api_key)

    @property
    def model_name(self) -> str:
        return self._model

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        """Send a chat completion. Returns dict when schema is given, str otherwise."""
        content_prompt = prompt
        if schema is not None:
            content_prompt = f"{prompt}\n\nRespond with valid JSON only, no explanation."

        start = time.monotonic()
        log.debug("llm.start", model=self._model, prompt_len=len(prompt))
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": content_prompt}],
            )
            content: str = response.choices[0].message.content or ""
            elapsed = time.monotonic() - start
            log.debug("llm.done", model=self._model, elapsed_s=round(elapsed, 3))
        except Exception:
            log.exception("llm.error", model=self._model)
            raise

        if schema is None:
            return content

        try:
            return json.loads(content)  # type: ignore[no-any-return]
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON parse failed for model {self._model!r}: {exc}") from exc
