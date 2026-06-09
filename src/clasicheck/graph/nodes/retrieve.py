"""Retrieve and stats node: gather comparables and compute the market baseline."""

import structlog

from clasicheck.application.retrieval import RetrievalService
from clasicheck.domain.statistics import InsufficientDataError, compute_stats
from clasicheck.graph.state import AppraisalState
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)


def retrieve_and_stats(
    state: AppraisalState,
    *,
    repository: ListingRepository,
    embeddings: EmbeddingProvider,
    top_k: int,
) -> AppraisalState:
    """Retrieve comparables for the target spec and compute market statistics."""
    if state["target_spec"] is None:
        log.error("node.retrieve.no_spec")
        return {**state, "errors": [*state["errors"], "retrieve: target_spec is None"]}

    # On retry, drop the GPU-tier filter so embedding similarity alone guides
    # selection. This handles tiers that exist in the taxonomy but have no
    # indexed comparables yet (e.g. RTX 2050 before a full re-ingest).
    relaxed = state["retrieval_attempts"] > 0
    log.info(
        "node.retrieve.start",
        gpu_tier=state["target_spec"].gpu_tier,
        relaxed=relaxed,
    )
    service = RetrievalService(repository=repository, embeddings=embeddings)
    result = service.retrieve(state["target_spec"], top_k=top_k, relaxed=relaxed)

    comparables = result.comparables
    stats = None
    if len(comparables) >= 2:
        try:
            stats = compute_stats([c.spec.price_lkr for c in comparables])
        except InsufficientDataError:
            pass

    log.info(
        "node.retrieve.done",
        comparables=len(comparables),
        has_stats=stats is not None,
    )
    return {
        **state,
        "comparables": comparables,
        "stats": stats,
        "retrieval_attempts": state["retrieval_attempts"] + 1,
    }
