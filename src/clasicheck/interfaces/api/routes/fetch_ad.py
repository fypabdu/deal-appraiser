"""Fetch-ad endpoint: resolve a single ikman.lk URL to its listing fields."""

import structlog
from fastapi import APIRouter, HTTPException

from clasicheck.adapters.scraping.ikman import fetch_single_ad
from clasicheck.interfaces.api.schemas import FetchAdResponse

log = structlog.get_logger(__name__)


def make_fetch_ad_router() -> APIRouter:
    router = APIRouter()

    @router.get("/fetch-ad", response_model=FetchAdResponse)  # type: ignore[misc]
    async def fetch_ad(url: str) -> FetchAdResponse:
        log.info("api.fetch_ad", url=url)
        listing = fetch_single_ad(url)
        if listing is None:
            log.warning("api.fetch_ad.failed", url=url)
            raise HTTPException(
                status_code=422,
                detail="Could not retrieve listing. Check the URL is a valid ikman.lk ad.",
            )
        return FetchAdResponse(
            title=listing.title,
            description=listing.description,
            price_lkr=listing.price_lkr,
            source_url=listing.source_url,
        )

    return router
