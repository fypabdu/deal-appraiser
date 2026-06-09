"""ChromaDB adapter: persistent vector store behind ListingRepository."""

from collections.abc import Sequence
from typing import Any, cast

import chromadb
import chromadb.api
import structlog

from clasicheck.domain.models import Comparable, LaptopSpec

log = structlog.get_logger(__name__)

_DEFAULT_COLLECTION_NAME = "listings"
_META_EMBED_MODEL_KEY = "embed_model"


class EmbedModelMismatchError(Exception):
    """Raised when the configured embed model does not match the stored collection tag."""


class ChromaListingRepository:
    """ListingRepository backed by a ChromaDB collection."""

    def __init__(
        self,
        *,
        client: chromadb.api.ClientAPI,
        embed_model: str,
        collection_name: str = _DEFAULT_COLLECTION_NAME,
    ) -> None:
        self._embed_model = embed_model
        existing = {c.name for c in client.list_collections()}

        if collection_name in existing:
            self._col = client.get_collection(collection_name)
            stored_model = self._col.metadata.get(_META_EMBED_MODEL_KEY, "")
            if stored_model and stored_model != embed_model:
                raise EmbedModelMismatchError(
                    f"Collection was built with embed model {stored_model!r} "
                    f"but {embed_model!r} is configured. Re-index or change the model."
                )
        else:
            self._col = client.create_collection(
                name=collection_name,
                # Cosine space keeps distances in [0, 1] for unit-normalised
                # embeddings (nomic-embed-text produces unit vectors), so the
                # conversion similarity = 1 - dist is correct. L2 space returns
                # distances of 40-150 for 768-dim vectors, collapsing all scores to 0.
                metadata={_META_EMBED_MODEL_KEY: embed_model, "hnsw:space": "cosine"},
            )
        log.info(
            "chroma.ready",
            collection=collection_name,
            embed_model=embed_model,
            count=self._col.count(),
        )

    def upsert(self, listing_id: str, spec: LaptopSpec, embedding: list[float]) -> None:
        listed_year = 0
        if spec.listed_at:
            try:
                listed_year = int(spec.listed_at[:4])
            except (ValueError, IndexError):
                pass
        metadata: dict[str, str | int | float | bool] = {
            "gpu_tier": spec.gpu_tier,
            "cpu_tier": spec.cpu_tier,
            "condition": spec.condition,
            "ram_gb": spec.ram_gb,
            "storage_gb": spec.storage_gb,
            "price_lkr": spec.price_lkr,
            "listed_year": listed_year,
            "spec_json": spec.model_dump_json(),
        }
        self._col.upsert(
            ids=[listing_id],
            embeddings=cast(list[Sequence[float]], [embedding]),
            metadatas=[metadata],
        )
        log.debug("chroma.upsert", listing_id=listing_id)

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
        # Build the metadata filter. Skip a tier when unknown/empty -- ChromaDB's
        # Rust backend throws "Error finding id" when n_results exceeds matched count.
        _skip = {"", "unknown"}
        where: dict[str, Any] = {}
        if gpu_tier not in _skip:
            where["gpu_tier"] = gpu_tier
        elif cpu_tier not in _skip:
            # For integrated-GPU laptops the CPU tier is the primary differentiator.
            where["cpu_tier"] = cpu_tier
        if condition not in _skip:
            where["condition"] = condition
        if ram_gb is not None:
            where["ram_gb"] = ram_gb
        if storage_gb is not None:
            where["storage_gb"] = storage_gb

        total = self._col.count()
        if total == 0:
            return []

        try:
            results = self._col.query(
                query_embeddings=cast(list[Sequence[float]], [embedding]),
                n_results=min(top_k, total),
                where=where if where else None,
                include=["metadatas", "distances"],
            )
        except Exception:
            # ChromaDB throws when n_results > matching items (e.g. very tight filter).
            # Return empty rather than crashing the graph.
            log.warning("chroma.query_failed", gpu_tier=gpu_tier, top_k=top_k)
            return []

        comparables: list[Comparable] = []
        ids = (results.get("ids") or [[]])[0]
        metadatas = (results.get("metadatas") or [[]])[0]
        distances = (results.get("distances") or [[]])[0]

        for lid, meta, dist in zip(ids, metadatas, distances, strict=False):
            spec = LaptopSpec.model_validate_json(str(meta["spec_json"]))
            # cosine distance = 1 - cosine_similarity, so similarity = 1 - dist.
            similarity = max(0.0, 1.0 - float(dist))
            comparables.append(
                Comparable(listing_id=lid, spec=spec, similarity_score=min(1.0, similarity))
            )

        log.debug(
            "chroma.query",
            gpu_tier=gpu_tier,
            cpu_tier=cpu_tier,
            condition=condition,
            returned=len(comparables),
        )
        return comparables

    def count(self) -> int:
        return int(self._col.count())

    def collection_info(self) -> dict[str, Any]:
        return {
            "count": self._col.count(),
            "embed_model": self._col.metadata.get(_META_EMBED_MODEL_KEY, ""),
            "collection": self._col.name,
        }

    def all_metadata(self) -> list[dict[str, Any]]:
        result = self._col.get(include=["metadatas"])
        return list(result.get("metadatas") or [])
