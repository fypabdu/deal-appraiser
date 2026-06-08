"""Verdict node: structured, constrained appraisal verdict from the LLM."""

import structlog

from clasicheck.domain.models import Verdict
from clasicheck.graph.state import AppraisalState
from clasicheck.ports.llm import LLMProvider

log = structlog.get_logger(__name__)

_VERDICT_PROMPT = """\
You are appraising a second-hand laptop listing in Sri Lanka.

Target listing:
{target_json}

Market statistics (LKR):
  Median: {median}
  IQ band: {low_band} - {high_band}
  Min: {min}, Max: {max}
  Sample size: {sample_size}

Comparables used:
{comparables_summary}

Return a JSON object with exactly these fields:
- verdict: one of "great_deal", "fair", "overpriced", "insufficient_data"
- recommended_price: a float between {min} and {max} representing a fair price in LKR
- used_comparable_ids: a list of listing id strings you used as evidence
"""


class _VerdictResponse:
    """Internal schema for LLM structured output."""

    from pydantic import BaseModel

    class Model(BaseModel):
        verdict: str
        recommended_price: float
        used_comparable_ids: list[str]


def verdict_node(state: AppraisalState, *, llm: LLMProvider) -> AppraisalState:
    """Call the LLM for a constrained verdict and clamp the recommendation to stats."""
    if state["target_spec"] is None or state["stats"] is None:
        log.error("node.verdict.missing_prereqs")
        return {**state, "errors": [*state["errors"], "verdict: missing target_spec or stats"]}

    spec = state["target_spec"]
    stats = state["stats"]
    comparables_summary = "\n".join(
        f"  {c.listing_id}: {c.spec.brand} {c.spec.model} @ {c.spec.price_lkr:.0f} LKR"
        for c in state["comparables"]
    )
    prompt = _VERDICT_PROMPT.format(
        target_json=spec.model_dump_json(indent=2),
        median=stats.median,
        low_band=stats.low_band,
        high_band=stats.high_band,
        min=stats.min,
        max=stats.max,
        sample_size=stats.sample_size,
        comparables_summary=comparables_summary or "  (none)",
    )
    log.info("node.verdict.start", model=llm.model_name)

    from pydantic import BaseModel

    class VerdictSchema(BaseModel):
        verdict: str
        recommended_price: float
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

        log.info("node.verdict.done", verdict=verdict, recommended_price=recommended_price)
        return {
            **state,
            "verdict": verdict,
            "recommended_price": recommended_price,
            "verdict_attempts": state["verdict_attempts"] + 1,
        }
    except (ValueError, KeyError) as exc:
        log.error("node.verdict.failed", error=str(exc))
        return {
            **state,
            "verdict_attempts": state["verdict_attempts"] + 1,
            "errors": [*state["errors"], f"verdict: {exc}"],
        }
