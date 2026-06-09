"""Unit tests for hybrid retrieval service."""

import pytest

from clasicheck.application.retrieval import RetrievalService
from clasicheck.domain.models import LaptopSpec
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository


def _make_spec(
    *,
    gpu_tier: str = "rtx_3060",
    cpu_rank: int = 14,
    gpu_rank: int = 15,
    ram_gb: int = 16,
    storage_gb: int = 512,
    price_lkr: float = 300000.0,
    source_url: str = "https://ikman.lk/1",
) -> LaptopSpec:
    return LaptopSpec(
        brand="Dell",
        model="XPS 15",
        cpu="i7-11800H",
        gpu="RTX 3060",
        ram_gb=ram_gb,
        storage_gb=storage_gb,
        storage_type="SSD",
        condition="used",
        price_lkr=price_lkr,
        source_url=source_url,
        cpu_tier="i7_11th",
        gpu_tier=gpu_tier,
        cpu_rank=cpu_rank,
        gpu_rank=gpu_rank,
    )


def _seeded_repo(specs: list[tuple[str, LaptopSpec]]) -> FakeListingRepository:
    embed = FakeEmbeddingProvider()
    repo = FakeListingRepository()
    for lid, spec in specs:
        vector = embed.embed(spec.model_dump_json())
        repo.upsert(lid, spec, vector)
    return repo


@pytest.mark.unit
def test_retrieve_returns_matching_tier(monkeypatch: pytest.MonkeyPatch) -> None:
    target = _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/target")
    repo = _seeded_repo(
        [
            ("id-1", _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/1")),
            ("id-2", _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/2")),
            ("id-3", _make_spec(gpu_tier="gtx_1650", source_url="https://ikman.lk/3")),
        ]
    )
    embed = FakeEmbeddingProvider()
    service = RetrievalService(repository=repo, embeddings=embed)
    result = service.retrieve(target, top_k=10)
    assert all(c.spec.gpu_tier == "rtx_3060" for c in result.comparables)
    assert len(result.comparables) == 2


@pytest.mark.unit
def test_retrieve_ranked_by_similarity() -> None:
    target = _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/target")
    specs = [
        (
            "id-1",
            _make_spec(gpu_tier="rtx_3060", price_lkr=100000, source_url="https://ikman.lk/1"),
        ),
        (
            "id-2",
            _make_spec(gpu_tier="rtx_3060", price_lkr=300000, source_url="https://ikman.lk/2"),
        ),
        (
            "id-3",
            _make_spec(gpu_tier="rtx_3060", price_lkr=500000, source_url="https://ikman.lk/3"),
        ),
    ]
    repo = _seeded_repo(specs)
    embed = FakeEmbeddingProvider()
    service = RetrievalService(repository=repo, embeddings=embed)
    result = service.retrieve(target, top_k=10)
    scores = [c.similarity_score for c in result.comparables]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.unit
def test_retrieve_top_k_limits_results() -> None:
    specs = [
        (f"id-{i}", _make_spec(gpu_tier="rtx_3060", source_url=f"https://ikman.lk/{i}"))
        for i in range(8)
    ]
    repo = _seeded_repo(specs)
    embed = FakeEmbeddingProvider()
    service = RetrievalService(repository=repo, embeddings=embed)
    target = _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/target")
    result = service.retrieve(target, top_k=3)
    assert len(result.comparables) <= 3


@pytest.mark.unit
def test_retrieve_empty_store_returns_empty() -> None:
    repo = FakeListingRepository()
    embed = FakeEmbeddingProvider()
    service = RetrievalService(repository=repo, embeddings=embed)
    target = _make_spec()
    result = service.retrieve(target, top_k=10)
    assert result.comparables == []
    assert result.total_searched == 0


@pytest.mark.unit
def test_retrieve_relaxed_ignores_gpu_tier_filter() -> None:
    # The target has rtx_2050 but only rtx_3060 items are in the store.
    # Strict retrieval returns nothing; relaxed should return cross-tier results.
    target = _make_spec(gpu_tier="rtx_2050", source_url="https://ikman.lk/target")
    repo = _seeded_repo(
        [
            ("id-1", _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/1")),
            ("id-2", _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/2")),
        ]
    )
    embed = FakeEmbeddingProvider()
    service = RetrievalService(repository=repo, embeddings=embed)

    strict = service.retrieve(target, top_k=10, relaxed=False)
    assert len(strict.comparables) == 0

    relaxed = service.retrieve(target, top_k=10, relaxed=True)
    assert len(relaxed.comparables) == 2
