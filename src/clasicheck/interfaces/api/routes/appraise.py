"""Appraise endpoint: run the appraisal graph over a single listing."""

import structlog
from fastapi import APIRouter, HTTPException

from clasicheck.adapters.scraping.ikman import fetch_single_ad
from clasicheck.domain.models import Verdict
from clasicheck.graph.builder import run_appraisal
from clasicheck.interfaces.api.schemas import (
    AppraiseRequest,
    AppraiseResponse,
    ComparableOut,
    StatsOut,
)
from clasicheck.interfaces.web.charts import build_chart_data
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)


def make_appraise_router(
    llm: LLMProvider,
    embeddings: EmbeddingProvider,
    repository: ListingRepository,
    *,
    top_k: int = 10,
    min_comparables: int = 3,
) -> APIRouter:
    """Return the appraise router bound to the provided service dependencies."""
    router = APIRouter()

    @router.post("/appraise", response_model=AppraiseResponse)  # type: ignore[misc]
    async def appraise(req: AppraiseRequest) -> AppraiseResponse:
        title = req.title
        description = req.description
        price_lkr = req.price_lkr

        # If any required field is absent, try to fill from the source URL.
        if title is None or description is None or price_lkr is None:
            log.info("api.appraise.fetching_ad", url=req.source_url)
            listing = fetch_single_ad(req.source_url)
            if listing is None:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "title, description, and price_lkr were not provided and "
                        "could not be fetched from the URL. Supply the fields manually "
                        "or use a valid ikman.lk ad URL."
                    ),
                )
            title = title or listing.title
            description = description or listing.description
            price_lkr = price_lkr or listing.price_lkr

        log.info("api.appraise", url=req.source_url, price=price_lkr)
        state = run_appraisal(
            title=title,
            description=description,
            price_lkr=price_lkr,
            source_url=req.source_url,
            llm=llm,
            embeddings=embeddings,
            repository=repository,
            top_k=top_k,
            min_comparables=min_comparables,
        )

        verdict = state.get("verdict")
        stats_data = state.get("stats")
        rendered = state.get("rendered_text", "")
        recommended = state.get("recommended_price")

        if verdict is None or stats_data is None or recommended is None:
            log.warning("api.appraise.insufficient_data", url=req.source_url)
            empty_stats = StatsOut(
                median=0.0,
                iqr=0.0,
                min=0.0,
                max=0.0,
                sample_size=0,
                low_band=0.0,
                high_band=0.0,
            )
            return AppraiseResponse(
                verdict=Verdict.INSUFFICIENT_DATA,
                rendered_text="Not enough comparable listings in the store to appraise this item. Run ingestion first.",
                recommended_price=price_lkr,
                stats=empty_stats,
                comparables=[],
            )

        stats_out = StatsOut(
            median=stats_data.median,
            iqr=stats_data.iqr,
            min=stats_data.min,
            max=stats_data.max,
            sample_size=stats_data.sample_size,
            low_band=stats_data.low_band,
            high_band=stats_data.high_band,
        )
        comparables_out = [
            ComparableOut(
                listing_id=c.listing_id,
                brand=c.spec.brand,
                model=c.spec.model,
                price_lkr=c.spec.price_lkr,
                similarity_score=c.similarity_score,
                source_url=c.spec.source_url,
                condition=c.spec.condition,
                listed_at=c.spec.listed_at,
                ram_gb=c.spec.ram_gb,
                storage_gb=c.spec.storage_gb,
                storage_type=c.spec.storage_type,
            )
            for c in state.get("comparables", [])
        ]
        appraise_response = AppraiseResponse(
            verdict=verdict,
            rendered_text=rendered,
            recommended_price=recommended,
            verdict_reason=state.get("verdict_reason", ""),
            stats=stats_out,
            comparables=comparables_out,
        )
        chart_data = build_chart_data(appraise_response, target_price=price_lkr)
        appraise_response.chart_data = chart_data
        return appraise_response

    return router
