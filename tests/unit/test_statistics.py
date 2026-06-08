"""Unit tests for robust market statistics."""

import pytest

from clasicheck.domain.statistics import InsufficientDataError, compute_stats


@pytest.mark.unit
def test_known_inputs_produce_known_outputs() -> None:
    prices = [100_000, 110_000, 120_000, 130_000, 140_000, 150_000, 160_000]
    stats = compute_stats(prices)
    assert stats.median == 130_000.0
    assert stats.sample_size == 7
    assert stats.min == 100_000.0
    assert stats.max == 160_000.0
    assert stats.iqr > 0


@pytest.mark.unit
def test_confidence_band_contains_median() -> None:
    prices = [100_000, 110_000, 120_000, 130_000, 140_000]
    stats = compute_stats(prices)
    assert stats.low_band <= stats.median <= stats.high_band


@pytest.mark.unit
def test_outlier_resistance_vs_mean() -> None:
    # Median should be much closer to the cluster than mean when outliers exist.
    prices = [100_000, 105_000, 110_000, 115_000, 120_000, 1_000_000]
    stats = compute_stats(prices)
    cluster_center = 110_000
    mean = sum(prices) / len(prices)
    assert abs(stats.median - cluster_center) < abs(mean - cluster_center)


@pytest.mark.unit
def test_small_sample_still_computes() -> None:
    prices = [100_000, 200_000]
    stats = compute_stats(prices)
    assert stats.sample_size == 2
    assert stats.median == 150_000.0


@pytest.mark.unit
def test_single_item_raises_insufficient_data() -> None:
    with pytest.raises(InsufficientDataError):
        compute_stats([100_000])


@pytest.mark.unit
def test_empty_raises_insufficient_data() -> None:
    with pytest.raises(InsufficientDataError):
        compute_stats([])


@pytest.mark.unit
def test_verdict_threshold_fair() -> None:
    prices = [100_000, 110_000, 120_000, 130_000, 140_000]
    stats = compute_stats(prices)
    # A price at the median should be within the band
    assert stats.low_band <= stats.median <= stats.high_band


@pytest.mark.unit
def test_stats_are_deterministic() -> None:
    prices = [200_000, 150_000, 300_000, 250_000, 180_000]
    s1 = compute_stats(prices)
    s2 = compute_stats(prices)
    assert s1.median == s2.median
    assert s1.iqr == s2.iqr
