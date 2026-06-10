"""Verdict node: structured, constrained appraisal verdict from the LLM."""

import structlog

from clasicheck.domain.models import Verdict
from clasicheck.graph.state import AppraisalState
from clasicheck.ports.llm import LLMProvider

log = structlog.get_logger(__name__)

_VERDICT_PROMPT = """\
You are appraising a laptop listing on a second-hand marketplace in Sri Lanka.

TARGET LISTING:
{target_json}

MARKET STATISTICS for comparable listings (LKR):
  Median:   {median}
  Fair band: {low_band} - {high_band}
  Min:      {min}  |  Max: {max}
  Sample:   {sample_size} listings

COMPARABLE LISTINGS DETAIL:
{comparables_summary}

APPRAISAL RULES:
1. Compare the target price to the fair band (25th-75th percentile of comparables).
   - Below low_band = great_deal  (price is below the floor -- strong deal regardless of condition)
   - Within band = fair
   - Above high_band = overpriced
2. Adjust for significant spec differences vs comparables:
   - More RAM, larger/faster storage, newer GPU => may justify higher price
   - Older CPU gen, HDD vs SSD, worse GPU => price should be lower
3. Value additions:
   - windows_included=true adds value (Windows license)
   - warranty_months > 0 adds value (+3,000-8,000 LKR per year of remaining warranty)
4. Condition matters for context but does NOT override the band rule:
   - If comparables are mostly used and target is new, note this in verdict_reason
   - A new listing priced BELOW the floor is still a great_deal -- condition makes it even better value
5. Base your verdict on EVIDENCE from the comparable listings. Name specific listings.

Return a JSON object with exactly these fields:
- verdict: one of "great_deal", "fair", "overpriced", "insufficient_data"
- recommended_price: a float -- the fair price you would recommend for this listing (LKR)
- verdict_reason: 2-4 sentences explaining your verdict with specific evidence (comparable prices, spec differences, value additions)
- used_comparable_ids: list of listing id strings you relied on most heavily
{correction_block}\
"""

_CORRECTION_BLOCK = """\

CORRECTION -- YOUR PREVIOUS VERDICT WAS WRONG:
{detail}
You must fix your verdict to be consistent with the price band evidence above.
"""


def _comp_summary_line(c) -> str:  # type: ignore[no-untyped-def]
    spec = c.spec
    storage = f"{spec.storage_gb}GB {spec.storage_type}" if spec.storage_gb else "?"
    ram = f"{spec.ram_gb}GB RAM" if spec.ram_gb else "? RAM"
    listed = f" (listed {spec.listed_at})" if spec.listed_at else ""
    win = " +Win" if spec.windows_included else ""
    warr = f" +{spec.warranty_months}mo warr" if spec.warranty_months else ""
    return (
        f"  {c.listing_id}: {spec.brand} {spec.model} | {ram} | {storage} | "
        f"CPU:{spec.cpu_tier} GPU:{spec.gpu_tier} | cond:{spec.condition} | "
        f"{spec.price_lkr:.0f} LKR{win}{warr}{listed}"
    )


class _VerdictResponse:
    """Internal schema for LLM structured output."""

    from pydantic import BaseModel

    class Model(BaseModel):
        verdict: str
        recommended_price: float
        verdict_reason: str
        used_comparable_ids: list[str]


def verdict_node(state: AppraisalState, *, llm: LLMProvider) -> AppraisalState:
    """Call the LLM for a constrained verdict and clamp the recommendation to stats."""
    if state["target_spec"] is None or state["stats"] is None:
        log.error("node.verdict.missing_prereqs")
        return {**state, "errors": [*state["errors"], "verdict: missing target_spec or stats"]}

    spec = state["target_spec"]
    stats = state["stats"]
    comparables_summary = (
        "\n".join(_comp_summary_line(c) for c in state["comparables"]) or "  (none)"
    )

    prior_violation = state.get("band_violation", "")
    correction_block = _CORRECTION_BLOCK.format(detail=prior_violation) if prior_violation else ""

    prompt = _VERDICT_PROMPT.format(
        target_json=spec.model_dump_json(indent=2),
        median=stats.median,
        low_band=stats.low_band,
        high_band=stats.high_band,
        min=stats.min,
        max=stats.max,
        sample_size=stats.sample_size,
        comparables_summary=comparables_summary,
        correction_block=correction_block,
    )
    log.info(
        "node.verdict.start",
        model=llm.model_name,
        band_correction=bool(prior_violation),
    )

    from pydantic import BaseModel

    class VerdictSchema(BaseModel):
        verdict: str
        recommended_price: float
        verdict_reason: str
        used_comparable_ids: list[str]

    try:
        raw = llm.complete(prompt, schema=VerdictSchema)
        if not isinstance(raw, dict):
            raise ValueError(f"Expected dict, got {type(raw).__name__}")

        verdict_str = str(raw.get("verdict", "insufficient_data"))
        try:
            verdict = Verdict(verdict_str)
        except ValueError:
            verdict = Verdict.INSUFFICIENT_DATA

        raw_price = float(raw.get("recommended_price", stats.median))
        # Clamp to observed price range so the LLM cannot invent out-of-range numbers.
        recommended_price = max(stats.min, min(stats.max, raw_price))
        verdict_reason = str(raw.get("verdict_reason", ""))

        # Detect band inconsistency and write the violation hint for the retry edge.
        price = spec.price_lkr
        band_violation = ""
        if price < stats.low_band and verdict == Verdict.OVERPRICED:
            band_violation = (
                f"Price {price:,.0f} LKR is below the fair-band floor {stats.low_band:,.0f} LKR. "
                f"A price below the floor is a great_deal by definition -- it cannot be overpriced."
            )
            log.warning(
                "node.verdict.band_violation",
                llm_verdict="overpriced",
                price=price,
                low_band=stats.low_band,
            )
        elif price > stats.high_band and verdict == Verdict.GREAT_DEAL:
            band_violation = (
                f"Price {price:,.0f} LKR is above the fair-band ceiling {stats.high_band:,.0f} LKR. "
                f"A price above the ceiling is overpriced by definition -- it cannot be a great_deal."
            )
            log.warning(
                "node.verdict.band_violation",
                llm_verdict="great_deal",
                price=price,
                high_band=stats.high_band,
            )

        log.info(
            "node.verdict.done",
            verdict=verdict,
            recommended_price=recommended_price,
            band_violation=bool(band_violation),
        )
        return {
            **state,
            "verdict": verdict,
            "recommended_price": recommended_price,
            "verdict_reason": verdict_reason,
            "band_violation": band_violation,
            "verdict_attempts": state["verdict_attempts"] + 1,
        }
    except (ValueError, KeyError) as exc:
        log.error("node.verdict.failed", error=str(exc))
        return {
            **state,
            "verdict_attempts": state["verdict_attempts"] + 1,
            "errors": [*state["errors"], f"verdict: {exc}"],
        }
