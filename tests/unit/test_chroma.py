"""Unit tests for the ChromaDB adapter (in-memory client, no disk I/O)."""

import itertools

import pytest

from clasicheck.adapters.storage.chroma import ChromaListingRepository, EmbedModelMismatchError
from clasicheck.domain.models import LaptopSpec

# Each test gets a unique collection name to avoid EphemeralClient shared state.
_col_counter = itertools.count(1)


def _make_spec(source_url: str = "https://ikman.lk/1") -> LaptopSpec:
    return LaptopSpec(
        brand="Dell",
        model="XPS 15",
        cpu="i7-11800H",
        gpu="RTX 3060",
        ram_gb=16,
        storage_gb=512,
        storage_type="SSD",
        condition="used",
        price_lkr=300000.0,
        source_url=source_url,
        cpu_tier="i7_11th",
        gpu_tier="rtx_3060",
        cpu_rank=14,
        gpu_rank=15,
    )


def _make_chroma_repo(embed_model: str = "nomic-embed-text") -> ChromaListingRepository:
    """Return a ChromaListingRepository with a unique collection name to avoid shared state."""
    import chromadb

    col_name = f"listings_{next(_col_counter)}"
    return ChromaListingRepository(
        client=chromadb.EphemeralClient(), embed_model=embed_model, collection_name=col_name
    )


@pytest.mark.unit
def test_upsert_and_count() -> None:
    repo = _make_chroma_repo()
    repo.upsert("id-1", _make_spec(), [0.1] * 768)
    assert repo.count() == 1


@pytest.mark.unit
def test_upsert_deduplicates_by_id() -> None:
    repo = _make_chroma_repo()
    repo.upsert("id-1", _make_spec(), [0.1] * 768)
    repo.upsert("id-1", _make_spec(source_url="https://ikman.lk/2"), [0.2] * 768)
    assert repo.count() == 1


@pytest.mark.unit
def test_query_returns_comparable() -> None:
    repo = _make_chroma_repo()
    repo.upsert("id-1", _make_spec(), [0.1] * 768)
    results = repo.query(embedding=[0.1] * 768, gpu_tier="rtx_3060", top_k=5)
    assert len(results) == 1
    assert results[0].listing_id == "id-1"


@pytest.mark.unit
def test_query_filters_by_gpu_tier() -> None:
    repo = _make_chroma_repo()
    spec_rtx = _make_spec(source_url="https://ikman.lk/1")
    spec_gtx = LaptopSpec(
        brand="HP",
        model="Envy",
        cpu="i5",
        gpu="GTX 1650",
        ram_gb=8,
        storage_gb=256,
        storage_type="SSD",
        condition="used",
        price_lkr=150000.0,
        source_url="https://ikman.lk/2",
        cpu_tier="i5_11th",
        gpu_tier="gtx_1650",
        cpu_rank=12,
        gpu_rank=11,
    )
    repo.upsert("id-rtx", spec_rtx, [0.1] * 768)
    repo.upsert("id-gtx", spec_gtx, [0.1] * 768)
    results = repo.query(embedding=[0.1] * 768, gpu_tier="rtx_3060", top_k=10)
    assert all(r.spec.gpu_tier == "rtx_3060" for r in results)


@pytest.mark.unit
def test_embed_model_mismatch_raises() -> None:
    import chromadb

    client = chromadb.EphemeralClient()
    col_name = f"listings_{next(_col_counter)}"
    repo1 = ChromaListingRepository(client=client, embed_model="model-a", collection_name=col_name)
    repo1.upsert("id-1", _make_spec(), [0.1] * 4)
    # Second instance with a different embed model on the same collection
    with pytest.raises(EmbedModelMismatchError, match="model-b"):
        ChromaListingRepository(client=client, embed_model="model-b", collection_name=col_name)


@pytest.mark.unit
def test_collection_info_contains_keys() -> None:
    repo = _make_chroma_repo()
    info = repo.collection_info()
    assert "count" in info
    assert "embed_model" in info
    assert info["embed_model"] == "nomic-embed-text"
