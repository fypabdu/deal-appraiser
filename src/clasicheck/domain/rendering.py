"""Pure verdict renderer: builds a grounded human explanation from computed values only."""

from clasicheck.domain.models import Comparable, LaptopSpec, MarketStats, Verdict

_LABEL = {
    Verdict.GREAT_DEAL: "Great Deal",
    Verdict.FAIR: "Fair Price",
    Verdict.OVERPRICED: "Overpriced",
    Verdict.INSUFFICIENT_DATA: "Insufficient Data",
}

_TEMPLATE = """\
Verdict: {label}

Target: {brand} {model} ({cpu}, {gpu}, {ram_gb} GB RAM, {storage_gb} GB {storage_type}, {condition})
Listed price: LKR {price_lkr:,.0f}

Market baseline ({sample_size} comparable listings):
  Median: LKR {median:,.0f}
  Fair-value band: LKR {low_band:,.0f} - {high_band:,.0f}
  Range: LKR {min:,.0f} - {max:,.0f}

Recommended price: LKR {recommended_price:,.0f}
{comparables_section}"""

_COMPARABLE_ROW = "  - {brand} {model}: LKR {price:,.0f} (similarity {score:.0%})"


def render_verdict(
    *,
    target: LaptopSpec,
    verdict: Verdict,
    stats: MarketStats,
    recommended_price: float,
    comparables: list[Comparable],
) -> str:
    """Return a plain-text appraisal explanation built entirely from computed values."""
    comp_lines = [
        _COMPARABLE_ROW.format(
            brand=c.spec.brand,
            model=c.spec.model,
            price=c.spec.price_lkr,
            score=c.similarity_score,
        )
        for c in comparables
    ]
    comparables_section = "Comparables used:\n" + "\n".join(comp_lines) if comp_lines else ""
    return _TEMPLATE.format(
        label=_LABEL[verdict],
        brand=target.brand,
        model=target.model,
        cpu=target.cpu,
        gpu=target.gpu,
        ram_gb=target.ram_gb,
        storage_gb=target.storage_gb,
        storage_type=target.storage_type,
        condition=target.condition,
        price_lkr=target.price_lkr,
        sample_size=stats.sample_size,
        median=stats.median,
        low_band=stats.low_band,
        high_band=stats.high_band,
        min=stats.min,
        max=stats.max,
        recommended_price=recommended_price,
        comparables_section=comparables_section,
    )
