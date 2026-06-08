"""Contract tests: any ListingRepository implementation must pass these."""

import pytest

from clasicheck.domain.models import LaptopSpec
from clasicheck.ports.repository import ListingRepository
from tests.fakes import FakeListingRepository


def _make_spec(
    *,
    brand: str = "Dell",
    cpu_tier: str = "i7_11th",
    gpu_tier: str = "rtx_3060",
    cpu_rank: int = 14,
    gpu_rank: int = 15,
    ram_gb: int = 16,
    storage_gb: int = 512,
    price_lkr: float = 300000.0,
    source_url: str = "https://ikman.lk/1",
) -> LaptopSpec:
    return LaptopSpec(
        brand=brand,
        model="XPS 15",
        cpu="i7-11800H",
        gpu="RTX 3060",
        ram_gb=ram_gb,
        storage_gb=storage_gb,
        storage_type="SSD",
        condition="used",
        price_lkr=price_lkr,
        source_url=source_url,
        cpu_tier=cpu_tier,
        gpu_tier=gpu_tier,
        cpu_rank=cpu_rank,
        gpu_rank=gpu_rank,
    )


@pytest.fixture
def repo() -> FakeListingRepository:
    return FakeListingRepository()


@pytest.mark.unit
def test_repo_satisfies_protocol(repo: FakeListingRepository) -> None:
    assert isinstance(repo, ListingRepository)


@pytest.mark.unit
def test_upsert_and_count(repo: FakeListingRepository) -> None:
    spec = _make_spec()
    repo.upsert("id-1", spec, [0.1, 0.2])
    assert repo.count() == 1


@pytest.mark.unit
def test_upsert_deduplicates_by_id(repo: FakeListingRepository) -> None:
    spec = _make_spec(price_lkr=100000.0)
    repo.upsert("id-1", spec, [0.1, 0.2])
    spec2 = _make_spec(price_lkr=200000.0)
    repo.upsert("id-1", spec2, [0.1, 0.2])
    assert repo.count() == 1


@pytest.mark.unit
def test_query_returns_by_gpu_tier(repo: FakeListingRepository) -> None:
    repo.upsert("id-1", _make_spec(gpu_tier="rtx_3060", source_url="https://ikman.lk/1"), [1.0] * 4)
    repo.upsert("id-2", _make_spec(gpu_tier="gtx_1650", source_url="https://ikman.lk/2"), [0.5] * 4)
    results = repo.query(embedding=[1.0] * 4, gpu_tier="rtx_3060", top_k=10)
    assert all(r.spec.gpu_tier == "rtx_3060" for r in results)
    assert len(results) == 1


@pytest.mark.unit
def test_query_top_k_limits_results(repo: FakeListingRepository) -> None:
    for i in range(5):
        repo.upsert(
            f"id-{i}",
            _make_spec(source_url=f"https://ikman.lk/{i}"),
            [float(i)] * 4,
        )
    results = repo.query(embedding=[1.0] * 4, gpu_tier="rtx_3060", top_k=3)
    assert len(results) <= 3


@pytest.mark.unit
def test_collection_info_returns_dict(repo: FakeListingRepository) -> None:
    info = repo.collection_info()
    assert "count" in info
    assert "embed_model" in info
