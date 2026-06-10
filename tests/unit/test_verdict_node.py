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


class _LLMAlwaysReturns:
    """LLM stub that returns a fixed verdict regardless of evidence."""

    def __init__(self, verdict: str, recommended_price: float = 100_000.0) -> None:
        self.model_name = "stub"
        self._verdict = verdict
        self._price = recommended_price

    def complete(self, prompt: str, *, schema: type | None = None) -> object:
        return {
            "verdict": self._verdict,
            "recommended_price": self._price,
            "verdict_reason": "stub",
            "used_comparable_ids": [],
        }


def _state_with_price(price: float) -> AppraisalState:
    """State where target price is set to an explicit value."""
    spec = normalize_spec(
        brand="HP",
        model="ProBook 640",
        cpu="i5-8365U",
        gpu="Intel UHD",
        ram_gb=8,
        storage_gb=256,
        storage_type="SSD",
        condition="new",
        price_lkr=price,
        source_url="https://ikman.lk/target",
    )
    stats = MarketStats(
        median=99_000.0,
        iqr=23_625.0,
        min=80_000.0,
        max=120_000.0,
        sample_size=10,
        low_band=87_188.0,
        high_band=110_812.0,
    )
    comparable = Comparable(listing_id="c1", spec=_spec(99_000.0), similarity_score=0.95)
    base = initial_state(
        title="HP ProBook 640",
        description="i5 8th gen",
        price_lkr=price,
        source_url="https://ikman.lk/target",
    )
    return {**base, "target_spec": spec, "comparables": [comparable], "stats": stats}


@pytest.mark.unit
def test_band_override_below_floor_cannot_be_overpriced() -> None:
    # Price 77,500 is below low_band 87,188 -- LLM says overpriced, must be corrected.
    state = verdict_node(
        _state_with_price(77_500.0),
        llm=_LLMAlwaysReturns("overpriced"),  # type: ignore[arg-type]
    )
    assert state["verdict"] == Verdict.GREAT_DEAL


@pytest.mark.unit
def test_band_override_above_ceiling_cannot_be_great_deal() -> None:
    # Price 125,000 is above high_band 110,812 -- LLM says great_deal, must be corrected.
    state = verdict_node(
        _state_with_price(125_000.0),
        llm=_LLMAlwaysReturns("great_deal"),  # type: ignore[arg-type]
    )
    assert state["verdict"] == Verdict.OVERPRICED


@pytest.mark.unit
def test_band_override_within_band_lllm_verdict_preserved() -> None:
    # Price 99,000 is inside the band -- LLM spec-aware call should be kept as-is.
    state = verdict_node(
        _state_with_price(99_000.0),
        llm=_LLMAlwaysReturns("overpriced"),  # type: ignore[arg-type]
    )
    assert state["verdict"] == Verdict.OVERPRICED
