"""ListingRepository port: vendor-neutral interface for the listing vector store."""

from typing import Any, Protocol, runtime_checkable

from clasicheck.domain.models import Comparable, LaptopSpec


@runtime_checkable
class ListingRepository(Protocol):
    """Interface for storing and querying embedded laptop listings."""

    def upsert(self, listing_id: str, spec: LaptopSpec, embedding: list[float]) -> None:
        """Insert or update a listing by ID. Idempotent on the same ID."""
        ...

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
        """Return up to top_k comparables filtered by tier and condition, ranked by similarity."""
        ...

    def count(self) -> int:
        """Return the total number of listings stored."""
        ...

    def collection_info(self) -> dict[str, Any]:
        """Return metadata about the collection (count, embed_model, etc.)."""
        ...

    def all_metadata(self) -> list[dict[str, Any]]:
        """Return every document's metadata dict (no embeddings) for bulk analytics."""
        ...
