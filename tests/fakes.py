"""Deterministic test fakes for all ports. Fast, no network, no side effects."""

import hashlib
import math
from typing import Any

from clasicheck.domain.models import Verdict


class FakeLLMProvider:
    """Deterministic LLM fake: echoes inputs or returns minimal valid JSON."""

    model_name: str = "fake-llm"

    def complete(self, prompt: str, *, schema: type[Any] | None = None) -> str | dict[str, Any]:
        if schema is None:
            return f"fake response for: {prompt[:40]}"
        # Return a minimal dict whose fields satisfy the schema's required fields
        # by introspecting the Pydantic model's field defaults.
        fields: dict[str, Any] = {}
        for name, field_info in schema.model_fields.items():
            if field_info.default is not None and not callable(field_info.default):
                fields[name] = field_info.default
            else:
                fields[name] = _default_for_annotation(field_info.annotation)
        return fields


class FakeEmbeddingProvider:
    """Deterministic embedding fake: derives vectors from text hashes."""

    model_name: str = "fake-embed"
    dimension: int = 16

    def embed(self, text: str) -> list[float]:
        seed = int(hashlib.md5(text.encode()).hexdigest(), 16)
        values = [math.sin(seed + i) for i in range(self.dimension)]
        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


def _default_for_annotation(annotation: Any) -> Any:
    """Return a safe zero-value for a type annotation."""
    origin = getattr(annotation, "__origin__", None)
    if annotation is str or annotation == "str":
        return "fake"
    if annotation is int or annotation == "int":
        return 1
    if annotation is float or annotation == "float":
        return 1.0
    if annotation is bool or annotation == "bool":
        return False
    if origin is list:
        return []
    if origin is dict:
        return {}
    # Enum subclass: return first member
    try:
        if issubclass(annotation, Verdict):
            return Verdict.FAIR
    except TypeError:
        pass
    return None
