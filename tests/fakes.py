"""Deterministic test fakes for all ports. Fast, no network, no side effects."""

import hashlib
import math
from typing import Any

from pydantic_core import PydanticUndefined

from clasicheck.domain.models import Comparable, LaptopSpec, Verdict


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
            if field_info.default is not PydanticUndefined and not callable(field_info.default):
                fields[name] = field_info.default
            else:
                fields[name] = _default_for_annotation(field_info.annotation, field_name=name)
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


class FakeListingRepository:
    """In-memory listing store for unit tests."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[LaptopSpec, list[float]]] = {}

    def upsert(self, listing_id: str, spec: LaptopSpec, embedding: list[float]) -> None:
        self._store[listing_id] = (spec, embedding)

    def query(
        self,
        embedding: list[float],
        *,
        gpu_tier: str,
        cpu_tier: str = "",
        condition: str = "",
        top_k: int,
        ram_gb: int | None = None,
        storage_gb: int | None = None,
    ) -> list[Comparable]:
        def _cosine(a: list[float], b: list[float]) -> float:
            dot = sum(x * y for x, y in zip(a, b, strict=False))
            na = math.sqrt(sum(x * x for x in a)) or 1.0
            nb = math.sqrt(sum(x * x for x in b)) or 1.0
            return dot / (na * nb)

        _skip = {"", "unknown"}
        results = []
        for lid, (spec, emb) in self._store.items():
            # Mirror ChromaDB adapter: skip gpu_tier filter when empty or "unknown";
            # fall back to cpu_tier filter for integrated-GPU laptops.
            if gpu_tier not in _skip:
                if spec.gpu_tier != gpu_tier:
                    continue
            elif cpu_tier not in _skip:
                if spec.cpu_tier != cpu_tier:
                    continue
            if condition not in _skip and spec.condition != condition:
                continue
            if ram_gb is not None and spec.ram_gb != ram_gb:
                continue
            if storage_gb is not None and spec.storage_gb != storage_gb:
                continue
            score = _cosine(embedding, emb)
            results.append(
                Comparable(listing_id=lid, spec=spec, similarity_score=max(0.0, min(1.0, score)))
            )
        results.sort(key=lambda c: c.similarity_score, reverse=True)
        return results[:top_k]

    def count(self) -> int:
        return len(self._store)

    def collection_info(self) -> dict[str, Any]:
        return {"count": self.count(), "embed_model": "fake-embed"}

    def all_metadata(self) -> list[dict[str, Any]]:
        return [
            {
                "gpu_tier": spec.gpu_tier,
                "cpu_tier": spec.cpu_tier,
                "condition": spec.condition,
                "ram_gb": spec.ram_gb,
                "storage_gb": spec.storage_gb,
                "price_lkr": spec.price_lkr,
                "listed_year": int(spec.listed_at[:4]) if spec.listed_at else 0,
                "spec_json": spec.model_dump_json(),
            }
            for spec, _ in self._store.values()
        ]


def _default_for_annotation(annotation: Any, field_name: str = "") -> Any:
    """Return a safe zero-value for a type annotation."""
    origin = getattr(annotation, "__origin__", None)
    if annotation is str or annotation == "str":
        # Return a valid enum value string for known enum-backed string fields
        if field_name == "verdict":
            return "fair"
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
