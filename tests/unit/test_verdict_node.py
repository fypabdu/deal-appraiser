"""Unit tests for the structured verdict node."""

import pytest

from clasicheck.domain.models import Comparable, MarketStats, Verdict
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.graph.nodes.verdict import verdict_node
from clasicheck.graph.state import AppraisalState, initial_state
from tests.fakes import FakeLLMProvider


def _spec(price: float = 150000.0):  # type: ignore[no-untyped-def]
    return normalize_spec(
        brand="Dell",
        model="XPS 15",
        cpu="i7-1165G7",
        gpu="Iris Xe",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="used",
        price_lkr=price,
        source_url="https://ikman.lk/target",
    )


def _state_ready() -> AppraisalState:
    spec = _spec()
    comparable = Comparable(listing_id="comp-1", spec=_spec(140000.0), similarity_score=0.9)
    stats = MarketStats(
        median=140000.0,
        iqr=10000.0,
        min=120000.0,
        max=160000.0,
        sample_size=5,
        low_band=132500.0,
        high_band=147500.0,
    )
    base = initial_state(
        title="Dell XPS 15",
        description="used",
        price_lkr=150000.0,
        source_url="https://ikman.lk/target",
    )
    return {**base, "target_spec": spec, "comparables": [comparable], "stats": stats}


@pytest.mark.unit
def test_verdict_node_sets_verdict_and_price() -> None:
    state = verdict_node(_state_ready(), llm=FakeLLMProvider())
    assert state["verdict"] in list(Verdict)
    assert state["recommended_price"] is not None
    assert state["recommended_price"] > 0


@pytest.mark.unit
def test_verdict_node_increments_attempt_counter() -> None:
    state = verdict_node(_state_ready(), llm=FakeLLMProvider())
    assert state["verdict_attempts"] == 1


@pytest.mark.unit
def test_verdict_node_clamps_recommended_price_to_stats_range() -> None:
    class HighPriceLLM:
        model_name: str = "high-price"

        def complete(self, prompt: str, *, schema: type | None = None) -> object:
            return {
                "verdict": "fair",
                "recommended_price": 999_999_999.0,
                "used_comparable_ids": [],
            }

    state = verdict_node(_state_ready(), llm=HighPriceLLM())  # type: ignore[arg-type]
    assert state["recommended_price"] is not None
    stats = _state_ready()["stats"]
    assert stats is not None
    assert state["recommended_price"] <= stats.max


@pytest.mark.unit
def test_verdict_node_missing_prereqs_records_error() -> None:
    base = initial_state(title="t", description="d", price_lkr=1.0, source_url="https://x.com")
    state = verdict_node(base, llm=FakeLLMProvider())
    assert len(state["errors"]) >= 1
    assert "verdict" in state["errors"][0]
