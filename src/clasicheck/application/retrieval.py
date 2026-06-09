"""Hybrid retrieval service: metadata filter then embedding rank."""

import structlog

from clasicheck.domain.models import LaptopSpec, RetrievalResult
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)


class RetrievalService:
    """Retrieves comparables using GPU-tier metadata filter ranked by embedding similarity."""

    def __init__(self, *, repository: ListingRepository, embeddings: EmbeddingProvider) -> None:
        self._repo = repository
        self._embeddings = embeddings

    def retrieve(self, target: LaptopSpec, *, top_k: int, relaxed: bool = False) -> RetrievalResult:
        """Return ranked comparables for target, filtered by tier and condition.

        Pass 1 (relaxed=False):
          - Filter by GPU tier if available; fall back to CPU tier for integrated-GPU laptops.
          - Filter by condition (new/used/refurbished).
          - Exclude the target listing itself (same source_url).

        Pass 2 (relaxed=True, graph retry):
          - Drop the GPU/CPU tier filter so broader embedding similarity guides selection.
          - Drop the condition filter.
          - Still exclude self.

        The graph's next_after_retrieve edge retries on thin market (< min_comparables),
        which triggers relaxed=True on the second attempt.
        """
        total = self._repo.count()
        if total == 0:
            log.info("retrieval.empty_store")
            return RetrievalResult(comparables=[], total_searched=0)

        gpu_tier = "" if relaxed else target.gpu_tier
        cpu_tier = "" if relaxed else target.cpu_tier
        condition = "" if relaxed else target.condition
        log.info(
            "retrieval.start",
            gpu_tier=gpu_tier or "any",
            cpu_tier=cpu_tier or "any",
            condition=condition or "any",
            top_k=top_k,
            store_size=total,
            relaxed=relaxed,
        )
        # Fetch a larger pool so we still have top_k after self-exclusion.
        embedding = self._embeddings.embed(target.model_dump_json())
        raw = self._repo.query(
            embedding=embedding,
            gpu_tier=gpu_tier,
            cpu_tier=cpu_tier,
            condition=condition,
            top_k=top_k + 1,
        )
        # Exclude the listing being appraised -- it is often already in the store
        # and would otherwise appear as its own nearest neighbour (similarity ~1.0).
        comparables = [c for c in raw if c.spec.source_url != target.source_url][:top_k]
        log.info(
            "retrieval.done",
            returned=len(comparables),
            gpu_tier=gpu_tier or "any",
            condition=condition or "any",
        )
        return RetrievalResult(comparables=comparables, total_searched=total)
