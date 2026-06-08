"""Unit tests for the retrieve and stats graph node."""

import pytest

from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.graph.nodes.retrieve import retrieve_and_stats
from clasicheck.graph.state import AppraisalState, initial_state
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository


def _seeded_repo() -> FakeListingRepository:
    repo = FakeListingRepository()
    embed = FakeEmbeddingProvider()
    for i in range(5):
        spec = normalize_spec(
            brand="Dell",
            model=f"XPS-{i}",
            cpu="i7-1165G7",
            gpu="Iris Xe",
            ram_gb=16,
            storage_gb=512,
            storage_type="SSD",
            condition="used",
            price_lkr=140000.0 + i * 5000,
            source_url=f"https://ikman.lk/{i}",
        )
        repo.upsert(f"id-{i}", spec, embed.embed(spec.model_dump_json()))
    return repo


def _state_with_spec() -> AppraisalState:
    spec = normalize_spec(
        brand="HP",
        model="Envy",
        cpu="i7-1165G7",
        gpu="Iris Xe",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="used",
        price_lkr=150000.0,
        source_url="https://ikman.lk/target",
    )
    base = initial_state(
        title="HP Envy i7",
        description="good condition",
        price_lkr=150000.0,
        source_url="https://ikman.lk/target",
    )
    return {**base, "target_spec": spec}


@pytest.mark.unit
def test_retrieve_node_fills_comparables_and_stats() -> None:
    repo = _seeded_repo()
    state = retrieve_and_stats(
        _state_with_spec(),
        repository=repo,
        embeddings=FakeEmbeddingProvider(),
        top_k=10,
    )
    assert len(state["comparables"]) > 0
    assert state["stats"] is not None
    assert state["stats"].sample_size >= 2


@pytest.mark.unit
def test_retrieve_node_increments_attempt_counter() -> None:
    repo = _seeded_repo()
    state = retrieve_and_stats(
        _state_with_spec(),
        repository=repo,
        embeddings=FakeEmbeddingProvider(),
        top_k=10,
    )
    assert state["retrieval_attempts"] == 1


@pytest.mark.unit
def test_retrieve_node_empty_store_sets_stats_none() -> None:
    state = retrieve_and_stats(
        _state_with_spec(),
        repository=FakeListingRepository(),
        embeddings=FakeEmbeddingProvider(),
        top_k=10,
    )
    assert state["comparables"] == []
    assert state["stats"] is None


@pytest.mark.unit
def test_retrieve_node_missing_spec_records_error() -> None:
    base = initial_state(title="t", description="d", price_lkr=1.0, source_url="https://x.com")
    state = retrieve_and_stats(
        base,
        repository=FakeListingRepository(),
        embeddings=FakeEmbeddingProvider(),
        top_k=10,
    )
    assert len(state["errors"]) == 1
    assert "retrieve" in state["errors"][0]
