"""Pure verdict renderer: builds a grounded human explanation from computed values only."""

from clasicheck.domain.models import Comparable, LaptopSpec, MarketStats, Verdict

_LABEL = {
    Verdict.GREAT_DEAL: "GREAT DEAL",
    Verdict.FAIR: "FAIR PRICE",
    Verdict.OVERPRICED: "OVERPRICED",
    Verdict.INSUFFICIENT_DATA: "INSUFFICIENT DATA",
}

_TEMPLATE = """\
Verdict: {label}

Listing:  {listing_name}
Specs:    {specs_line}
Condition: {condition}
Price:    LKR {price_lkr:,.0f}
{value_additions}
Market data ({sample_size} comparable listings{date_range_note}):
  Median:      LKR {median:,.0f}
  Fair band:   LKR {low_band:,.0f} - LKR {high_band:,.0f}
  Full range:  LKR {min:,.0f} - LKR {max:,.0f}

{price_note}
Analysis: {verdict_reason}

Recommended: LKR {recommended_price:,.0f}\
"""


def _known(val: str) -> str | None:
    """Return val if it is not empty or a placeholder, else None."""
    return None if not val or val.strip().lower() in ("unknown", "n/a", "none", "-") else val


def _listing_name(target: LaptopSpec) -> str:
    brand = _known(target.brand)
    model = _known(target.model)
    parts = [p for p in [brand, model] if p]
    return " ".join(parts) or "Laptop (brand/model not identified)"


def _specs_line(target: LaptopSpec) -> str:
    parts: list[str] = []
    cpu = _known(target.cpu)
    if cpu:
        parts.append(cpu)
    gpu = _known(target.gpu)
    if gpu:
        parts.append(gpu)
    parts.append(f"{target.ram_gb} GB RAM")
    parts.append(f"{target.storage_gb} GB {target.storage_type}")
    return ", ".join(parts)


def _price_note(target_price: float, median: float, low_band: float, high_band: float) -> str:
    pct = (target_price - median) / median * 100
    direction = "above" if pct >= 0 else "below"
    line = f"Listed price is {abs(pct):.1f}% {direction} the median."
    if low_band <= target_price <= high_band:
        line += " This falls within the fair-value band."
    elif target_price < low_band:
        line += " This is below the fair-value band -- a strong deal."
    else:
        line += " This is above the fair-value band."
    return line


def _value_additions(target: LaptopSpec) -> str:
    lines: list[str] = []
    if target.windows_included:
        lines.append("  + Windows OS included (approx. LKR 15,000 retail value)")
    if target.warranty_months:
        lines.append(f"  + {target.warranty_months} months warranty remaining")
    return ("\n".join(lines) + "\n") if lines else ""


def _date_range_note(comparables: list[Comparable]) -> str:
    dates = [c.spec.listed_at for c in comparables if c.spec.listed_at]
    if not dates:
        return ""
    min_d, max_d = min(dates), max(dates)
    if min_d == max_d:
        return f", listed {min_d}"
    return f", listed {min_d} to {max_d}"


def render_verdict(
    *,
    target: LaptopSpec,
    verdict: Verdict,
    stats: MarketStats,
    recommended_price: float,
    comparables: list[Comparable],
    verdict_reason: str = "",
) -> str:
    """Return a plain-text appraisal explanation built entirely from computed values."""
    condition_str = _known(target.condition) or "not specified"
    return _TEMPLATE.format(
        label=_LABEL[verdict],
        listing_name=_listing_name(target),
        specs_line=_specs_line(target),
        condition=condition_str,
        value_additions=_value_additions(target),
        price_lkr=target.price_lkr,
        sample_size=stats.sample_size,
        date_range_note=_date_range_note(comparables),
        median=stats.median,
        low_band=stats.low_band,
        high_band=stats.high_band,
        min=stats.min,
        max=stats.max,
        price_note=_price_note(target.price_lkr, stats.median, stats.low_band, stats.high_band),
        verdict_reason=verdict_reason or "See comparable listings for context.",
        recommended_price=recommended_price,
    )
