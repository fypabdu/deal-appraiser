"""GET /api/stats -- market index statistics, cached per process lifetime."""

from typing import Any

import structlog
from fastapi import APIRouter

from clasicheck.application.stats import StatsService
from clasicheck.domain.market_summary import MarketSummary
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)


def make_stats_router(*, repository: ListingRepository) -> APIRouter:
    router = APIRouter()
    service = StatsService(repository)
    _cache: dict[str, Any] = {}

    @router.get("/api/stats", response_model=MarketSummary)  # type: ignore[misc]
    async def market_stats(refresh: bool = False) -> MarketSummary:
        if refresh or "summary" not in _cache:
            _cache["summary"] = service.compute()
            log.info("stats.refreshed", total=_cache["summary"].total)
        result: MarketSummary = _cache["summary"]
        return result

    return router
