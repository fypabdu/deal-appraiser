"""Core domain models: the typed vocabulary of the system."""

from enum import StrEnum

from pydantic import BaseModel, Field


class RawListing(BaseModel):
    """An unprocessed listing scraped from a classified site."""

    title: str
    description: str
    price_lkr: float = Field(gt=0)
    source_url: str
    listed_at: str | None = None  # ISO-8601 date from MongoDB ObjectID timestamp


class LaptopSpec(BaseModel):
    """A normalized, taxonomy-ranked laptop specification."""

    brand: str
    model: str
    cpu: str
    gpu: str
    ram_gb: int = Field(gt=0)
    storage_gb: int = Field(gt=0)
    storage_type: str
    condition: str
    price_lkr: float = Field(gt=0, description="Price in Sri Lankan Rupees")
    source_url: str

    # Populated by the taxonomy normalizer
    cpu_tier: str
    gpu_tier: str
    cpu_rank: int = Field(ge=0)
    gpu_rank: int = Field(ge=0)

    # Scraped metadata -- not extracted by the LLM
    listed_at: str | None = None  # ISO-8601 date from MongoDB ObjectID timestamp

    # Extracted value additions
    windows_included: bool = False
    warranty_months: int = Field(default=0, ge=0)


class MarketStats(BaseModel):
    """Robust statistics computed over a set of comparable listings."""

    median: float
    iqr: float
    min: float
    max: float
    sample_size: int = Field(ge=0)
    low_band: float
    high_band: float


class Comparable(BaseModel):
    """A retrieved listing with its similarity score."""

    listing_id: str
    spec: LaptopSpec
    similarity_score: float = Field(ge=0.0, le=1.0)


class RetrievalResult(BaseModel):
    """Output of a hybrid retrieval pass."""

    comparables: list[Comparable]
    total_searched: int = Field(ge=0)


class Verdict(StrEnum):
    GREAT_DEAL = "great_deal"
    FAIR = "fair"
    OVERPRICED = "overpriced"
    INSUFFICIENT_DATA = "insufficient_data"


class Appraisal(BaseModel):
    """The final output of an appraisal run."""

    target: LaptopSpec
    verdict: Verdict
    explanation: str
    stats: MarketStats
    comparables: list[Comparable]
    recommended_price: float = Field(gt=0)
