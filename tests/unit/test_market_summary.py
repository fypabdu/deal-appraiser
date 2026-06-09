"""Unit tests for domain.market_summary.compute_market_summary."""

import json

import pytest

from clasicheck.domain.market_summary import compute_market_summary

pytestmark = pytest.mark.unit


def _meta(
    *,
    price: float = 100_000,
    condition: str = "new",
    ram_gb: int = 16,
    gpu_tier: str = "rtx_3050",
    cpu_tier: str = "i5_12th",
    listed_at: str | None = "2025-01-15",
    storage_type: str = "SSD",
    listed_year: int = 2025,
) -> dict[str, object]:
    spec = {
        "brand": "Test",
        "model": "X",
        "cpu": "i5",
        "gpu": "RTX 3050",
        "ram_gb": ram_gb,
        "storage_gb": 512,
        "storage_type": storage_type,
        "condition": condition,
        "price_lkr": price,
        "source_url": "https://example.com",
        "cpu_tier": cpu_tier,
        "gpu_tier": gpu_tier,
        "cpu_rank": 10,
        "gpu_rank": 5,
        "listed_at": listed_at,
        "windows_included": False,
        "warranty_months": 0,
    }
    return {
        "price_lkr": price,
        "condition": condition,
        "ram_gb": ram_gb,
        "storage_gb": 512,
        "gpu_tier": gpu_tier,
        "cpu_tier": cpu_tier,
        "listed_year": listed_year,
        "spec_json": json.dumps(spec),
    }


def test_empty_returns_zero_summary() -> None:
    s = compute_market_summary([])
    assert s.total == 0
    assert s.price_median == 0.0
    assert s.gpu_tier_stats == []
    assert s.latest_listed_at is None


def test_total_equals_record_count() -> None:
    records = [_meta(), _meta(price=120_000), _meta(price=80_000)]
    s = compute_market_summary(records)
    assert s.total == 3


def test_price_stats() -> None:
    records = [_meta(price=100_000), _meta(price=200_000), _meta(price=300_000)]
    s = compute_market_summary(records)
    assert s.price_min == 100_000
    assert s.price_max == 300_000
    assert s.price_median == 200_000


def test_condition_counts_normalised() -> None:
    records = [
        _meta(condition="new"),
        _meta(condition="brand new"),  # alias -> "new"
        _meta(condition="used"),
        _meta(condition="like new"),  # alias -> "used"
    ]
    s = compute_market_summary(records)
    assert s.condition_counts["new"] == 2
    assert s.condition_counts["used"] == 2


def test_condition_median_prices() -> None:
    records = [
        _meta(condition="new", price=200_000),
        _meta(condition="new", price=180_000),
        _meta(condition="used", price=100_000),
    ]
    s = compute_market_summary(records)
    assert s.condition_median_prices["new"] == 190_000
    assert s.condition_median_prices["used"] == 100_000


def test_ram_distribution_sorted() -> None:
    records = [_meta(ram_gb=32), _meta(ram_gb=8), _meta(ram_gb=16), _meta(ram_gb=16)]
    s = compute_market_summary(records)
    keys = list(s.ram_distribution.keys())
    assert keys == ["8 GB", "16 GB", "32 GB"]
    assert s.ram_distribution["16 GB"] == 2


def test_ram_below_4_excluded() -> None:
    records = [_meta(ram_gb=2), _meta(ram_gb=1), _meta(ram_gb=8)]
    s = compute_market_summary(records)
    assert "8 GB" in s.ram_distribution
    assert "2 GB" not in s.ram_distribution
    assert "1 GB" not in s.ram_distribution


def test_gpu_tier_stats_excludes_unknown() -> None:
    records = [
        _meta(gpu_tier="rtx_3050"),
        _meta(gpu_tier="unknown"),
        _meta(gpu_tier="unknown"),
    ]
    s = compute_market_summary(records)
    tiers = [g.tier for g in s.gpu_tier_stats]
    assert not any("Unknown" in t or t == "unknown" for t in tiers)
    assert s.unknown_gpu_count == 2


def test_gpu_tier_stats_capped_at_12() -> None:
    many_tiers = [f"tier_{i}" for i in range(20)]
    records = [_meta(gpu_tier=t, price=100_000) for t in many_tiers]
    s = compute_market_summary(records)
    assert len(s.gpu_tier_stats) <= 12


def test_gpu_tier_median_price() -> None:
    records = [
        _meta(gpu_tier="rtx_3050", price=150_000),
        _meta(gpu_tier="rtx_3050", price=170_000),
        _meta(gpu_tier="rtx_4050", price=250_000),
    ]
    s = compute_market_summary(records)
    by_tier = {g.tier: g for g in s.gpu_tier_stats}
    assert by_tier["RTX 3050"].median_price == 160_000
    assert by_tier["RTX 4050"].median_price == 250_000


def test_dates_from_spec_json() -> None:
    records = [
        _meta(listed_at="2024-03-01"),
        _meta(listed_at="2025-11-15"),
        _meta(listed_at="2023-07-20"),
    ]
    s = compute_market_summary(records)
    assert s.latest_listed_at == "2025-11-15"
    assert s.oldest_listed_at == "2023-07-20"


def test_year_counts() -> None:
    records = [_meta(listed_year=2024), _meta(listed_year=2024), _meta(listed_year=2025)]
    s = compute_market_summary(records)
    assert s.year_counts["2024"] == 2
    assert s.year_counts["2025"] == 1


def test_storage_type_counts() -> None:
    records = [_meta(storage_type="SSD"), _meta(storage_type="SSD"), _meta(storage_type="HDD")]
    s = compute_market_summary(records)
    assert s.storage_type_counts["SSD"] == 2
    assert s.storage_type_counts["HDD"] == 1
