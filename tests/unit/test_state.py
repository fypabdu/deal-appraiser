"""Unit tests for the appraisal graph state schema."""

import pytest

from clasicheck.domain.models import Comparable, LaptopSpec, MarketStats, Verdict
from clasicheck.graph.state import AppraisalState, initial_state


def _make_spec() -> LaptopSpec:
    return LaptopSpec(
        brand="Dell",
        model="XPS 15",
        cpu="i7-1165G7",
        gpu="Iris Xe",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="used",
        price_lkr=150000.0,
        source_url="https://ikman.lk/1",
        cpu_tier="i7_11th",
        gpu_tier="intel_iris_xe",
        cpu_rank=10,
        gpu_rank=4,
    )


def _make_stats() -> MarketStats:
    return MarketStats(
        median=140000.0,
        iqr=20000.0,
        min=100000.0,
        max=200000.0,
        sample_size=5,
        low_band=125000.0,
        high_band=155000.0,
    )


@pytest.mark.unit
def test_initial_state_has_required_input_fields() -> None:
    state = initial_state(
        title="Dell XPS 15 i7",
        description="good condition",
        price_lkr=150000.0,
        source_url="https://ikman.lk/1",
    )
    assert state["raw_title"] == "Dell XPS 15 i7"
    assert state["raw_description"] == "good condition"
    assert state["raw_price_lkr"] == 150000.0
    assert state["raw_source_url"] == "https://ikman.lk/1"


@pytest.mark.unit
def test_initial_state_has_empty_defaults() -> None:
    state = initial_state(
        title="t",
        description="d",
        price_lkr=1.0,
        source_url="https://x.com",
    )
    assert state["target_spec"] is None
    assert state["comparables"] == []
    assert state["stats"] is None
    assert state["verdict"] is None
    assert state["recommended_price"] is None
    assert state["rendered_text"] == ""
    assert state["retrieval_attempts"] == 0
    assert state["verdict_attempts"] == 0
    assert state["errors"] == []


@pytest.mark.unit
def test_state_update_sets_target_spec() -> None:
    state = initial_state(title="t", description="d", price_lkr=1.0, source_url="https://x.com")
    spec = _make_spec()
    updated: AppraisalState = {**state, "target_spec": spec}
    assert updated["target_spec"] == spec


@pytest.mark.unit
def test_state_update_appends_errors() -> None:
    state = initial_state(title="t", description="d", price_lkr=1.0, source_url="https://x.com")
    updated: AppraisalState = {**state, "errors": ["something went wrong"]}
    assert updated["errors"] == ["something went wrong"]


@pytest.mark.unit
def test_state_holds_full_appraisal_result() -> None:
    spec = _make_spec()
    stats = _make_stats()
    comparable = Comparable(listing_id="abc", spec=spec, similarity_score=0.9)
    state = initial_state(title="t", description="d", price_lkr=1.0, source_url="https://x.com")
    final: AppraisalState = {
        **state,
        "target_spec": spec,
        "comparables": [comparable],
        "stats": stats,
        "verdict": Verdict.FAIR,
        "recommended_price": 140000.0,
        "rendered_text": "Fair deal at this price.",
    }
    assert final["verdict"] == Verdict.FAIR
    assert len(final["comparables"]) == 1
    assert final["stats"] is not None
    assert final["stats"].median == 140000.0
