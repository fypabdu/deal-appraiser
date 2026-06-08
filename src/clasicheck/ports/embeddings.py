"""EmbeddingProvider port: the interface all embedding adapters must implement."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Vendor-neutral interface for text embeddings."""

    @property
    def model_name(self) -> str:
        """Identifier of the underlying embedding model."""
        ...

    @property
    def dimension(self) -> int:
        """Dimensionality of the embedding vectors produced."""
        ...

    def embed(self, text: str) -> list[float]:
        """Return a single embedding vector for text."""
        ...

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per text, in the same order."""
        ...
