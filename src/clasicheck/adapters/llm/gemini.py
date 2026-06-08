"""Gemini chat adapter: wraps the google-genai SDK behind LLMProvider."""

import json
import time
from typing import Any

import structlog
from google import genai

log = structlog.get_logger(__name__)


class GeminiLLMAdapter:
    """LLMProvider implementation backed by the Google Gemini API."""

    def __init__(self, *, api_key: str, model: str) -> None:
        self._model_name = model
        self._client = genai.Client(api_key=api_key)

    @property
    def model_name(self) -> str:
        return self._model_name

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        """Send a generation request. Returns dict when schema is given, str otherwise."""
        content_prompt = prompt
        if schema is not None:
            content_prompt = f"{prompt}\n\nRespond with valid JSON only, no explanation."

        start = time.monotonic()
        log.debug("llm.start", model=self._model_name, prompt_len=len(prompt))
        try:
            response = self._client.models.generate_content(
                model=self._model_name,
                contents=content_prompt,
            )
            content: str = response.text or ""
            elapsed = time.monotonic() - start
            log.debug("llm.done", model=self._model_name, elapsed_s=round(elapsed, 3))
        except Exception:
            log.exception("llm.error", model=self._model_name)
            raise

        if schema is None:
            return content

        try:
            return json.loads(content)  # type: ignore[no-any-return]
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON parse failed for model {self._model_name!r}: {exc}") from exc
