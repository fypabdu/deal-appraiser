import pytest
from pydantic import ValidationError

from clasicheck.domain.models import (
    Appraisal,
    Comparable,
    LaptopSpec,
    MarketStats,
    RawListing,
    RetrievalResult,
    Verdict,
)


@pytest.mark.unit
def test_raw_listing_valid() -> None:
    listing = RawListing(
        title="Dell XPS 13",
        description="i7 16GB 512GB SSD",
        price_lkr=150000,
        source_url="https://example.com/1",
    )
    assert listing.price_lkr == 150000


@pytest.mark.unit
def test_raw_listing_missing_title_raises() -> None:
    with pytest.raises(ValidationError):
        RawListing(description="desc", price_lkr=100, source_url="https://x.com")  # type: ignore[call-arg]


@pytest.mark.unit
def test_laptop_spec_valid() -> None:
    spec = LaptopSpec(
        brand="Dell",
        model="XPS 13",
        cpu="Intel Core i7-1185G7",
        gpu="Intel Iris Xe",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="used",
        price_lkr=150000,
        source_url="https://example.com/1",
        cpu_tier="i7_11th",
        gpu_tier="intel_iris_xe",
        cpu_rank=7,
        gpu_rank=3,
    )
    assert spec.ram_gb == 16


@pytest.mark.unit
def test_laptop_spec_negative_price_raises() -> None:
    with pytest.raises(ValidationError, match="price"):
        LaptopSpec(
            brand="Dell",
            model="XPS 13",
            cpu="i7",
            gpu="Iris",
            ram_gb=16,
            storage_gb=512,
            storage_type="SSD",
            condition="used",
            price_lkr=-1,
            source_url="https://example.com/1",
            cpu_tier="i7_11th",
            gpu_tier="intel_iris_xe",
            cpu_rank=7,
            gpu_rank=3,
        )


@pytest.mark.unit
def test_market_stats_valid() -> None:
    stats = MarketStats(
        median=120000.0,
        iqr=20000.0,
        min=90000.0,
        max=160000.0,
        sample_size=15,
        low_band=100000.0,
        high_band=140000.0,
    )
    assert stats.sample_size == 15


@pytest.mark.unit
def test_comparable_valid() -> None:
    comp = Comparable(
        listing_id="abc",
        spec=LaptopSpec(
            brand="HP",
            model="Envy",
            cpu="i5",
            gpu="Iris",
            ram_gb=8,
            storage_gb=256,
            storage_type="SSD",
            condition="used",
            price_lkr=100000,
            source_url="https://example.com/2",
            cpu_tier="i5_11th",
            gpu_tier="intel_iris_xe",
            cpu_rank=5,
            gpu_rank=3,
        ),
        similarity_score=0.92,
    )
    assert comp.similarity_score == 0.92


@pytest.mark.unit
def test_retrieval_result_valid() -> None:
    result = RetrievalResult(comparables=[], total_searched=0)
    assert result.total_searched == 0


@pytest.mark.unit
def test_verdict_enum_values() -> None:
    assert Verdict.GREAT_DEAL.value == "great_deal"
    assert Verdict.FAIR.value == "fair"
    assert Verdict.OVERPRICED.value == "overpriced"
    assert Verdict.INSUFFICIENT_DATA.value == "insufficient_data"


@pytest.mark.unit
def test_appraisal_serialization_roundtrip() -> None:
    spec = LaptopSpec(
        brand="Lenovo",
        model="ThinkPad",
        cpu="i7",
        gpu="MX450",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="new",
        price_lkr=200000,
        source_url="https://example.com/3",
        cpu_tier="i7_11th",
        gpu_tier="nvidia_mx",
        cpu_rank=7,
        gpu_rank=4,
    )
    stats = MarketStats(
        median=190000.0,
        iqr=15000.0,
        min=170000.0,
        max=220000.0,
        sample_size=8,
        low_band=175000.0,
        high_band=205000.0,
    )
    appraisal = Appraisal(
        target=spec,
        verdict=Verdict.FAIR,
        explanation="Price is in line with the market.",
        stats=stats,
        comparables=[],
        recommended_price=190000.0,
    )
    data = appraisal.model_dump()
    restored = Appraisal.model_validate(data)
    assert restored.verdict == Verdict.FAIR
    assert restored.stats.median == 190000.0
