"""Unit tests for the deterministic faithfulness guardrail."""

import pytest

from clasicheck.domain.models import Comparable, MarketStats
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.guardrails.faithfulness import FaithfulnessViolation, check_faithfulness


def _spec(price: float = 150000.0):  # type: ignore[no-untyped-def]
    return normalize_spec(
        brand="Dell",
        model="XPS 15",
        cpu="i7-1165G7",
        gpu="Iris Xe",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="used",
        price_lkr=price,
        source_url="https://ikman.lk/1",
    )


def _stats() -> MarketStats:
    return MarketStats(
        median=140000.0,
        iqr=10000.0,
        min=120000.0,
        max=160000.0,
        sample_size=5,
        low_band=132500.0,
        high_band=147500.0,
    )


@pytest.mark.unit
def test_faithfulness_passes_for_text_with_only_known_figures() -> None:
    stats = _stats()
    text = (
        "Listed price: LKR 150,000\n"
        "Median: LKR 140,000\n"
        "Fair-value band: LKR 132,500 - LKR 147,500\n"
        "Recommended price: LKR 140,000\n"
    )
    result = check_faithfulness(
        rendered_text=text,
        target=_spec(),
        stats=stats,
        recommended_price=140000.0,
        comparables=[],
    )
    assert result is None


@pytest.mark.unit
def test_faithfulness_fails_for_invented_price() -> None:
    stats = _stats()
    text = "The fair price is LKR 999,999 based on the market."
    result = check_faithfulness(
        rendered_text=text,
        target=_spec(),
        stats=stats,
        recommended_price=140000.0,
        comparables=[],
    )
    assert isinstance(result, FaithfulnessViolation)
    assert "999999" in result.detail or "999,999" in result.detail


@pytest.mark.unit
def test_faithfulness_passes_when_comparable_price_in_text() -> None:
    stats = _stats()
    comp = Comparable(listing_id="c1", spec=_spec(138000.0), similarity_score=0.9)
    text = "Comparable: 138,000 LKR"
    result = check_faithfulness(
        rendered_text=text,
        target=_spec(),
        stats=stats,
        recommended_price=140000.0,
        comparables=[comp],
    )
    assert result is None


@pytest.mark.unit
def test_faithfulness_ignores_small_integers() -> None:
    stats = _stats()
    # Sample size (5), RAM (16 GB), storage (512 GB) are expected in text
    text = "Sample size: 5 listings. RAM: 16 GB."
    result = check_faithfulness(
        rendered_text=text,
        target=_spec(),
        stats=stats,
        recommended_price=140000.0,
        comparables=[],
    )
    assert result is None
