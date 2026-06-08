"""LLMProvider port: the interface all chat/completion adapters must implement."""

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LLMProvider(Protocol):
    """Vendor-neutral interface for text generation."""

    @property
    def model_name(self) -> str:
        """Identifier of the underlying model."""
        ...

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        """Generate a completion.

        Args:
            prompt: The full prompt string to send.
            schema: When provided, the provider must return a dict conforming to
                    the given Pydantic model's fields. When None, return raw text.

        Returns:
            A string when schema is None, or a dict when schema is given.
        """
        ...
