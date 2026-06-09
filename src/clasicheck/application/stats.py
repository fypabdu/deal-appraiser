"""StatsService: computes market-wide statistics from the listing corpus."""

import structlog

from clasicheck.domain.market_summary import MarketSummary, compute_market_summary
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)


class StatsService:
    def __init__(self, repository: ListingRepository) -> None:
        self._repo = repository

    def compute(self) -> MarketSummary:
        metadata = self._repo.all_metadata()
        log.info("stats.computing", total=len(metadata))
        summary = compute_market_summary(metadata)
        log.info("stats.computed", total=summary.total, gpu_tiers=len(summary.gpu_tier_stats))
        return summary
