"""Request and response schemas for the ClasiCheck API."""

from pydantic import BaseModel, Field

from clasicheck.domain.models import Verdict


class AppraiseRequest(BaseModel):
    source_url: str
    # When these three are omitted the appraise route fetches them from the
    # source_url automatically (ikman.lk only). Provide them to skip the fetch
    # or to appraise a listing that is not on ikman.
    title: str | None = None
    description: str | None = None
    price_lkr: float | None = Field(default=None, gt=0)


class FetchAdResponse(BaseModel):
    title: str
    description: str
    price_lkr: float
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
    source_url: str
    condition: str = ""
    listed_at: str | None = None
    ram_gb: int = 0
    storage_gb: int = 0
    storage_type: str = ""


class AppraiseResponse(BaseModel):
    verdict: Verdict
    rendered_text: str
    recommended_price: float
    verdict_reason: str = ""
    stats: StatsOut
    comparables: list[ComparableOut]
    chart_data: dict[str, object] | None = None
