"""Unit tests for the parse_target graph node."""

import pytest

from clasicheck.graph.nodes.parse_target import parse_target
from clasicheck.graph.state import AppraisalState, initial_state
from tests.fakes import FakeLLMProvider


def _state(price: float = 150000.0) -> AppraisalState:
    return initial_state(
        title="Dell XPS 15 i7 16GB 512GB SSD",
        description="Used, good condition, no damage",
        price_lkr=price,
        source_url="https://ikman.lk/1",
    )


@pytest.mark.unit
def test_parse_target_populates_spec() -> None:
    state = parse_target(_state(), llm=FakeLLMProvider())
    assert state["target_spec"] is not None
    assert state["errors"] == []


@pytest.mark.unit
def test_parse_target_preserves_raw_fields() -> None:
    state = parse_target(_state(), llm=FakeLLMProvider())
    assert state["raw_title"] == "Dell XPS 15 i7 16GB 512GB SSD"
    assert state["raw_price_lkr"] == 150000.0


@pytest.mark.unit
def test_parse_target_failure_records_error() -> None:
    class AlwaysFailLLM:
        model_name: str = "fail"

        def complete(self, prompt: str, *, schema: type | None = None) -> object:
            raise ValueError("LLM unavailable")

    state = parse_target(_state(), llm=AlwaysFailLLM())  # type: ignore[arg-type]
    assert state["target_spec"] is None
    assert len(state["errors"]) == 1
    assert "parse_target" in state["errors"][0]
