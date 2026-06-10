"""Unit tests for the conditional graph edges."""

import pytest

from clasicheck.domain.models import Comparable, MarketStats, Verdict
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.graph.edges import next_after_retrieve, next_after_verdict, next_after_verdict_node
from clasicheck.graph.state import AppraisalState, initial_state

_MIN_COMPARABLES = 3
_MAX_RETRIEVAL = 2
_MAX_VERDICT = 2


def _spec(price: float = 150000.0):  # type: ignore[no-untyped-def]
    return normalize_spec(
        brand="Dell",
        model="XPS",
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


def _base() -> AppraisalState:
    return initial_state(title="t", description="d", price_lkr=1.0, source_url="https://x.com")


def _enough_comparables() -> list[Comparable]:
    return [
        Comparable(listing_id=f"c{i}", spec=_spec(140000.0), similarity_score=0.9)
        for i in range(_MIN_COMPARABLES)
    ]


@pytest.mark.unit
def test_after_retrieve_proceeds_to_verdict_with_enough_comparables() -> None:
    state: AppraisalState = {
        **_base(),
        "target_spec": _spec(),
        "comparables": _enough_comparables(),
        "stats": _stats(),
        "retrieval_attempts": 1,
    }
    assert (
        next_after_retrieve(state, min_comparables=_MIN_COMPARABLES, max_attempts=_MAX_RETRIEVAL)
        == "verdict"
    )


@pytest.mark.unit
def test_after_retrieve_retries_on_thin_market() -> None:
    state: AppraisalState = {
        **_base(),
        "target_spec": _spec(),
        "comparables": [Comparable(listing_id="c0", spec=_spec(), similarity_score=0.9)],
        "stats": None,
        "retrieval_attempts": 1,
    }
    assert (
        next_after_retrieve(state, min_comparables=_MIN_COMPARABLES, max_attempts=_MAX_RETRIEVAL)
        == "retrieve"
    )


@pytest.mark.unit
def test_after_retrieve_fails_when_attempts_exhausted() -> None:
    state: AppraisalState = {
        **_base(),
        "target_spec": _spec(),
        "comparables": [],
        "stats": None,
        "retrieval_attempts": _MAX_RETRIEVAL,
    }
    assert (
        next_after_retrieve(state, min_comparables=_MIN_COMPARABLES, max_attempts=_MAX_RETRIEVAL)
        == "end"
    )


@pytest.mark.unit
def test_after_verdict_ends_when_verdict_passes_guard() -> None:
    state: AppraisalState = {
        **_base(),
        "target_spec": _spec(),
        "comparables": _enough_comparables(),
        "stats": _stats(),
        "verdict": Verdict.FAIR,
        "recommended_price": 140000.0,
        "rendered_text": (
            "Verdict: Fair Price\nListed price: LKR 150,000\n"
            "Median: LKR 140,000\nRecommended price: LKR 140,000\n"
        ),
        "verdict_attempts": 1,
    }
    assert next_after_verdict(state, max_attempts=_MAX_VERDICT) == "end"


@pytest.mark.unit
def test_after_verdict_retries_on_guard_failure() -> None:
    state: AppraisalState = {
        **_base(),
        "target_spec": _spec(),
        "comparables": _enough_comparables(),
        "stats": _stats(),
        "verdict": Verdict.FAIR,
        "recommended_price": 140000.0,
        "rendered_text": "The fair price is LKR 999,999 based on magic.",
        "verdict_attempts": 1,
    }
    assert next_after_verdict(state, max_attempts=_MAX_VERDICT) == "verdict"


@pytest.mark.unit
def test_after_verdict_ends_when_verdict_attempts_exhausted() -> None:
    state: AppraisalState = {
        **_base(),
        "target_spec": _spec(),
        "comparables": _enough_comparables(),
        "stats": _stats(),
        "verdict": Verdict.FAIR,
        "recommended_price": 140000.0,
        "rendered_text": "The fair price is LKR 999,999 based on magic.",
        "verdict_attempts": _MAX_VERDICT,
    }
    assert next_after_verdict(state, max_attempts=_MAX_VERDICT) == "end"


# --- next_after_verdict_node (band consistency check) ---


@pytest.mark.unit
def test_after_verdict_node_routes_to_render_when_no_violation() -> None:
    state: AppraisalState = {**_base(), "verdict_attempts": 1, "band_violation": ""}
    assert next_after_verdict_node(state, max_attempts=_MAX_VERDICT) == "render"


@pytest.mark.unit
def test_after_verdict_node_retries_on_band_violation_within_budget() -> None:
    state: AppraisalState = {
        **_base(),
        "verdict_attempts": 1,
        "band_violation": "Price 77,500 is below the floor 87,188.",
    }
    assert next_after_verdict_node(state, max_attempts=_MAX_VERDICT) == "verdict"


@pytest.mark.unit
def test_after_verdict_node_routes_to_render_when_budget_exhausted() -> None:
    # Violation persists but no more retries -- proceed to render for fallback override.
    state: AppraisalState = {
        **_base(),
        "verdict_attempts": _MAX_VERDICT,
        "band_violation": "Price 77,500 is below the floor 87,188.",
    }
    assert next_after_verdict_node(state, max_attempts=_MAX_VERDICT) == "render"
