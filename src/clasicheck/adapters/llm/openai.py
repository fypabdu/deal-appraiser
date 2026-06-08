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
        """Send a chat completion.

        When schema is a Pydantic model, uses function/tool calling so the API
        enforces the output structure -- no text parsing, no markdown fences.
        When schema is None, returns plain text.
        """
        start = time.monotonic()
        log.debug("llm.start", model=self._model, prompt_len=len(prompt))

        try:
            out: str | dict[str, Any]
            if schema is not None and hasattr(schema, "model_json_schema"):
                out = self._complete_with_tool(prompt, schema)
            elif schema is not None:
                out = self._complete_json_text(prompt)
            else:
                out = self._complete_text(prompt)
            elapsed = time.monotonic() - start
            log.debug("llm.done", model=self._model, elapsed_s=round(elapsed, 3))
            return out
        except Exception:
            log.exception("llm.error", model=self._model)
            raise

    def _complete_text(self, prompt: str) -> str:
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""

    def _complete_with_tool(self, prompt: str, schema: type[Any]) -> dict[str, Any]:
        """Force structured output via a function call definition."""
        tool_schema = schema.model_json_schema()
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[{"role": "user", "content": prompt}],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "extract",
                        "description": "Extract structured data from the text.",
                        "parameters": tool_schema,
                    },
                }
            ],
            tool_choice={"type": "function", "function": {"name": "extract"}},
        )
        tool_calls = response.choices[0].message.tool_calls
        if not tool_calls:
            raise ValueError(f"Model {self._model!r} returned no tool call")
        # tool_calls items are ChatCompletionMessageToolCall, which always has .function
        arguments: str = tool_calls[0].function.arguments  # type: ignore[union-attr]
        raw: dict[str, Any] = json.loads(arguments)
        return raw

    def _complete_json_text(self, prompt: str) -> dict[str, Any]:
        """Fallback for non-Pydantic schemas: parse JSON from plain text."""
        response = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {
                    "role": "user",
                    "content": f"{prompt}\n\nRespond with valid JSON only, no explanation.",
                }
            ],
        )
        content = response.choices[0].message.content or ""
        try:
            result: dict[str, Any] = json.loads(content)
            return result
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSON parse failed for model {self._model!r}: {exc}") from exc
