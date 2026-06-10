"""Appraisal graph state: the typed envelope the machine carries between nodes."""

from typing import TypedDict

from clasicheck.domain.models import Comparable, LaptopSpec, MarketStats, Verdict


class AppraisalState(TypedDict, total=True):
    """All data threaded through the appraisal graph.

    Raw* fields are the verbatim input. All other fields are populated
    progressively by nodes and start at a safe zero value.
    """

    # --- Input (always present) ---
    raw_title: str
    raw_description: str
    raw_price_lkr: float
    raw_source_url: str

    # --- Processing results ---
    target_spec: LaptopSpec | None
    comparables: list[Comparable]
    stats: MarketStats | None
    verdict: Verdict | None
    recommended_price: float | None
    verdict_reason: str
    rendered_text: str

    # --- Control ---
    retrieval_attempts: int
    verdict_attempts: int
    # Non-empty when the last verdict contradicted the price band; text is the
    # correction hint injected into the next verdict prompt.
    band_violation: str
    errors: list[str]


def initial_state(
    *,
    title: str,
    description: str,
    price_lkr: float,
    source_url: str,
) -> AppraisalState:
    """Return a fresh state seeded with the raw listing input."""
    return AppraisalState(
        raw_title=title,
        raw_description=description,
        raw_price_lkr=price_lkr,
        raw_source_url=source_url,
        target_spec=None,
        comparables=[],
        stats=None,
        verdict=None,
        recommended_price=None,
        verdict_reason="",
        rendered_text="",
        retrieval_attempts=0,
        verdict_attempts=0,
        band_violation="",
        errors=[],
    )
