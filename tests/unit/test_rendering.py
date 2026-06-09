"""Unit tests for the grounded verdict renderer."""

import pytest

from clasicheck.domain.models import Comparable, MarketStats, Verdict
from clasicheck.domain.rendering import render_verdict
from clasicheck.domain.taxonomy import normalize_spec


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
        source_url="https://ikman.lk/target",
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
def test_render_contains_only_computed_figures() -> None:
    stats = _stats()
    text = render_verdict(
        target=_spec(),
        verdict=Verdict.OVERPRICED,
        stats=stats,
        recommended_price=140000.0,
        comparables=[Comparable(listing_id="c1", spec=_spec(138000.0), similarity_score=0.9)],
    )
    assert "140,000" in text or "140000" in text
    assert "150,000" in text or "150000" in text


@pytest.mark.unit
def test_render_verdict_label_appears() -> None:
    text = render_verdict(
        target=_spec(),
        verdict=Verdict.GREAT_DEAL,
        stats=_stats(),
        recommended_price=130000.0,
        comparables=[],
    )
    assert "great" in text.lower() or "deal" in text.lower()


@pytest.mark.unit
def test_render_is_deterministic() -> None:
    spec = _spec()
    stats = _stats()
    comp = Comparable(listing_id="c1", spec=_spec(140000.0), similarity_score=0.95)
    result_a = render_verdict(
        target=spec,
        verdict=Verdict.FAIR,
        stats=stats,
        recommended_price=140000.0,
        comparables=[comp],
    )
    result_b = render_verdict(
        target=spec,
        verdict=Verdict.FAIR,
        stats=stats,
        recommended_price=140000.0,
        comparables=[comp],
    )
    assert result_a == result_b


@pytest.mark.unit
def test_render_insufficient_data_mentions_sample_size() -> None:
    text = render_verdict(
        target=_spec(),
        verdict=Verdict.INSUFFICIENT_DATA,
        stats=_stats(),
        recommended_price=140000.0,
        comparables=[],
    )
    assert "5" in text or "sample" in text.lower() or "insufficient" in text.lower()


@pytest.mark.unit
def test_render_unknown_fields_are_not_shown_raw() -> None:
    from clasicheck.domain.taxonomy import normalize_spec as ns

    # Spec where brand and model are not in any known taxonomy: normalize_spec
    # will produce "unknown" cpu_tier/gpu_tier but the brand/model fields are
    # passed through verbatim. To test the renderer we pass "unknown" strings.
    spec = ns(
        brand="unknown",
        model="unknown",
        cpu="unknown",
        gpu="unknown",
        ram_gb=8,
        storage_gb=256,
        storage_type="SSD",
        condition="unknown",
        price_lkr=120000.0,
        source_url="https://ikman.lk/1",
    )
    text = render_verdict(
        target=spec,
        verdict=Verdict.FAIR,
        stats=_stats(),
        recommended_price=130000.0,
        comparables=[],
    )
    # The word "unknown" should not appear literally anywhere in the output
    assert "unknown" not in text.lower(), f"Got 'unknown' in rendered text:\n{text}"


@pytest.mark.unit
def test_render_price_note_above_band() -> None:
    # Listed price 150k is above the fair band (132.5k-147.5k)
    text = render_verdict(
        target=_spec(150000.0),
        verdict=Verdict.OVERPRICED,
        stats=_stats(),
        recommended_price=140000.0,
        comparables=[],
    )
    assert "above" in text.lower()


@pytest.mark.unit
def test_render_price_note_within_band() -> None:
    # Listed price 140k is inside the fair band (132.5k-147.5k)
    text = render_verdict(
        target=_spec(140000.0),
        verdict=Verdict.FAIR,
        stats=_stats(),
        recommended_price=140000.0,
        comparables=[],
    )
    assert "fair-value band" in text.lower() or "within" in text.lower()
