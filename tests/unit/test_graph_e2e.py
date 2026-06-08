"""End-to-end tests for the compiled appraisal graph."""

import pytest

from clasicheck.domain.models import Verdict
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.graph.builder import build_graph, run_appraisal
from clasicheck.graph.state import initial_state
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider


def _seeded_repo(n: int = 5) -> FakeListingRepository:
    """Seed the repo with specs whose gpu_tier matches what FakeLLMProvider produces.

    FakeLLMProvider returns cpu='fake', gpu='fake' which normalize to gpu_tier='unknown'.
    """
    repo = FakeListingRepository()
    embed = FakeEmbeddingProvider()
    for i in range(n):
        spec = normalize_spec(
            brand="fake",
            model=f"fake-{i}",
            cpu="fake",
            gpu="fake",
            ram_gb=1,
            storage_gb=1,
            storage_type="SSD",
            condition="used",
            price_lkr=140000.0 + i * 2000,
            source_url=f"https://ikman.lk/{i}",
        )
        repo.upsert(f"id-{i}", spec, embed.embed(spec.model_dump_json()))
    return repo


@pytest.mark.unit
def test_happy_path_returns_appraisal() -> None:
    state = run_appraisal(
        title="Dell XPS 15 i7",
        description="used good condition",
        price_lkr=148000.0,
        source_url="https://ikman.lk/target",
        llm=FakeLLMProvider(),
        embeddings=FakeEmbeddingProvider(),
        repository=_seeded_repo(5),
    )
    assert state["target_spec"] is not None
    assert state["verdict"] in list(Verdict)
    assert state["rendered_text"]


@pytest.mark.unit
def test_build_graph_accepts_full_initial_state() -> None:
    graph = build_graph(
        llm=FakeLLMProvider(),
        embeddings=FakeEmbeddingProvider(),
        repository=_seeded_repo(5),
    )
    init = initial_state(
        title="Dell XPS 15 i7",
        description="used good condition",
        price_lkr=148000.0,
        source_url="https://ikman.lk/target",
    )
    result = graph.invoke(init)
    assert result["target_spec"] is not None
    assert result["verdict"] in list(Verdict)


@pytest.mark.unit
def test_thin_market_path_ends_gracefully() -> None:
    state = run_appraisal(
        title="Dell XPS 15 i7",
        description="used good condition",
        price_lkr=148000.0,
        source_url="https://ikman.lk/target",
        llm=FakeLLMProvider(),
        embeddings=FakeEmbeddingProvider(),
        repository=FakeListingRepository(),  # empty store
    )
    assert isinstance(state, dict)
    assert state["errors"] or state["retrieval_attempts"] > 0
