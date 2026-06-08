"""Request and response schemas for the ClasiCheck API."""

from pydantic import BaseModel, Field

from clasicheck.domain.models import Verdict


class AppraiseRequest(BaseModel):
    title: str
    description: str
    price_lkr: float = Field(gt=0)
    source_url: str


class StatsOut(BaseModel):
    median: float
    iqr: float
    min: float
    max: float
    sample_size: int
    low_band: float
    high_band: float


class ComparableOut(BaseModel):
    listing_id: str
    brand: str
    model: str
    price_lkr: float
    similarity_score: float


class AppraiseResponse(BaseModel):
    verdict: Verdict
    rendered_text: str
    recommended_price: float
    stats: StatsOut
    comparables: list[ComparableOut]
    chart_data: dict[str, object] | None = None
