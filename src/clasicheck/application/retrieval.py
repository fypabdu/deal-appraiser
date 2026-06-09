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
        """Return ranked comparables for target, filtered to the same GPU tier.

        When relaxed=True the GPU-tier filter is dropped so a broader
        embedding-similarity search is used. The graph uses this on retry when
        the strict filter returns too few comparables (e.g. a GPU tier that has
        not yet been ingested).
        """
        total = self._repo.count()
        if total == 0:
            log.info("retrieval.empty_store")
            return RetrievalResult(comparables=[], total_searched=0)

        gpu_tier = "" if relaxed else target.gpu_tier
        log.info(
            "retrieval.start",
            gpu_tier=gpu_tier or "any",
            top_k=top_k,
            store_size=total,
            relaxed=relaxed,
        )
        embedding = self._embeddings.embed(target.model_dump_json())
        comparables = self._repo.query(
            embedding=embedding,
            gpu_tier=gpu_tier,
            top_k=top_k,
        )
        log.info(
            "retrieval.done",
            returned=len(comparables),
            gpu_tier=gpu_tier or "any",
        )
        return RetrievalResult(comparables=comparables, total_searched=total)
