"""Deterministic faithfulness guard: reject any figure not grounded in computed data."""

import re
from dataclasses import dataclass

from clasicheck.domain.models import Comparable, LaptopSpec, MarketStats

# Only check numbers >= this threshold to avoid flagging sample sizes, RAM, etc.
_PRICE_THRESHOLD = 10_000


@dataclass(frozen=True)
class FaithfulnessViolation:
    """Returned when the rendered text contains an unsupported figure."""

    detail: str


def _extract_large_numbers(text: str) -> set[float]:
    """Extract all numeric values >= _PRICE_THRESHOLD from text."""
    cleaned = text.replace(",", "")
    matches = re.findall(r"\b\d+(?:\.\d+)?\b", cleaned)
    return {float(m) for m in matches if float(m) >= _PRICE_THRESHOLD}


def _allowed_values(
    *,
    target: LaptopSpec,
    stats: MarketStats,
    recommended_price: float,
    comparables: list[Comparable],
) -> set[float]:
    values: set[float] = {
        target.price_lkr,
        stats.median,
        stats.iqr,
        stats.min,
        stats.max,
        stats.low_band,
        stats.high_band,
        recommended_price,
    }
    for comp in comparables:
        values.add(comp.spec.price_lkr)
    return values


def check_faithfulness(
    *,
    rendered_text: str,
    target: LaptopSpec,
    stats: MarketStats,
    recommended_price: float,
    comparables: list[Comparable],
) -> FaithfulnessViolation | None:
    """Return None on pass or a FaithfulnessViolation naming the unsupported figure."""
    found = _extract_large_numbers(rendered_text)
    allowed = _allowed_values(
        target=target,
        stats=stats,
        recommended_price=recommended_price,
        comparables=comparables,
    )
    # Allow a small tolerance for floating-point formatting differences.
    for number in found:
        if not any(abs(number - a) < 1.0 for a in allowed):
            return FaithfulnessViolation(detail=f"Unsupported figure in rendered text: {number:g}")
    return None
