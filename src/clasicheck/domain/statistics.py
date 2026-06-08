"""Robust market statistics: median, IQR, and confidence band."""

from collections.abc import Sequence

from clasicheck.domain.models import MarketStats

_MIN_SAMPLE = 2
# Band width as a fraction of IQR on each side of the median.
_BAND_IQR_FACTOR = 0.75


class InsufficientDataError(Exception):
    """Raised when there are too few comparables to compute reliable statistics."""


def compute_stats(prices: Sequence[float | int]) -> MarketStats:
    """Compute robust statistics over a list of prices.

    Requires at least 2 data points; raises InsufficientDataError otherwise.
    """
    if len(prices) < _MIN_SAMPLE:
        raise InsufficientDataError(f"Need at least {_MIN_SAMPLE} comparables, got {len(prices)}.")

    sorted_prices: list[float] = [float(p) for p in sorted(prices)]
    n = len(sorted_prices)

    median = _percentile(sorted_prices, 50)
    q1 = _percentile(sorted_prices, 25)
    q3 = _percentile(sorted_prices, 75)
    iqr = q3 - q1

    half_band = _BAND_IQR_FACTOR * iqr
    low_band = max(sorted_prices[0], median - half_band)
    high_band = min(sorted_prices[-1], median + half_band)

    return MarketStats(
        median=median,
        iqr=iqr,
        min=sorted_prices[0],
        max=sorted_prices[-1],
        sample_size=n,
        low_band=low_band,
        high_band=high_band,
    )


def _percentile(sorted_data: Sequence[float | int], pct: float) -> float:
    """Return the pct-th percentile of already-sorted data using linear interpolation."""
    n = len(sorted_data)
    if n == 1:
        return sorted_data[0]
    index = (pct / 100) * (n - 1)
    lower = int(index)
    upper = min(lower + 1, n - 1)
    frac = index - lower
    return sorted_data[lower] + frac * (sorted_data[upper] - sorted_data[lower])
