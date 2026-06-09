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


@pytest.mark.unit
def test_retrieve_excludes_self() -> None:
    """The listing being appraised must not appear in its own comparables."""
    target = _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/target")
    embed = FakeEmbeddingProvider()
    repo = _seeded_repo(
        [
            # target itself (already ingested)
            ("self-id", target),
            ("id-1", _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/1")),
            ("id-2", _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/2")),
        ]
    )
    service = RetrievalService(repository=repo, embeddings=embed)
    result = service.retrieve(target, top_k=10)
    urls = {c.spec.source_url for c in result.comparables}
    assert target.source_url not in urls
    assert len(result.comparables) == 2


@pytest.mark.unit
def test_retrieve_condition_filter_strict() -> None:
    """Strict retrieval must filter by condition when target condition is known."""
    target = LaptopSpec(
        brand="HP",
        model="ProBook",
        cpu="i5-1135G7",
        gpu="Iris Xe",
        ram_gb=8,
        storage_gb=256,
        storage_type="SSD",
        condition="new",
        price_lkr=150000.0,
        source_url="https://ikman.lk/target",
        cpu_tier="i5_11th",
        gpu_tier="iris_xe",
        cpu_rank=10,
        gpu_rank=5,
    )

    def _used(url: str) -> LaptopSpec:
        return LaptopSpec(
            brand="HP",
            model="ProBook",
            cpu="i5-1135G7",
            gpu="Iris Xe",
            ram_gb=8,
            storage_gb=256,
            storage_type="SSD",
            condition="used",
            price_lkr=120000.0,
            source_url=url,
            cpu_tier="i5_11th",
            gpu_tier="iris_xe",
            cpu_rank=10,
            gpu_rank=5,
        )

    def _new(url: str) -> LaptopSpec:
        return LaptopSpec(
            brand="HP",
            model="ProBook",
            cpu="i5-1135G7",
            gpu="Iris Xe",
            ram_gb=8,
            storage_gb=256,
            storage_type="SSD",
            condition="new",
            price_lkr=155000.0,
            source_url=url,
            cpu_tier="i5_11th",
            gpu_tier="iris_xe",
            cpu_rank=10,
            gpu_rank=5,
        )

    embed = FakeEmbeddingProvider()
    repo = _seeded_repo(
        [
            ("u1", _used("https://ikman.lk/u1")),
            ("u2", _used("https://ikman.lk/u2")),
            ("n1", _new("https://ikman.lk/n1")),
            ("n2", _new("https://ikman.lk/n2")),
        ]
    )
    service = RetrievalService(repository=repo, embeddings=embed)
    result = service.retrieve(target, top_k=10)
    # iris_xe gpu_tier is unknown fallback -- FakeRepo applies cpu_tier filter,
    # and condition filter. All 4 share the same cpu_tier, but only 2 are "new".
    assert all(c.spec.condition == "new" for c in result.comparables)


@pytest.mark.unit
def test_retrieve_relaxed_drops_condition_filter() -> None:
    """Relaxed mode should return listings regardless of condition."""
    target = _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/target")

    # All stored listings have condition "new"; target has "used".
    def _new_spec(url: str) -> LaptopSpec:
        s = _make_spec(gpu_tier="rtx_3060", source_url=url)
        return s.model_copy(update={"condition": "new"})

    embed = FakeEmbeddingProvider()
    repo = _seeded_repo(
        [
            ("n1", _new_spec("https://ikman.lk/n1")),
            ("n2", _new_spec("https://ikman.lk/n2")),
        ]
    )
    service = RetrievalService(repository=repo, embeddings=embed)

    # target.condition == "used", store has "new" -- strict returns nothing
    strict = service.retrieve(target, top_k=10, relaxed=False)
    assert len(strict.comparables) == 0

    relaxed = service.retrieve(target, top_k=10, relaxed=True)
    assert len(relaxed.comparables) == 2
