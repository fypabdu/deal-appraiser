"""Unit tests for the ingestion pipeline."""

from pathlib import Path

import pytest

from clasicheck.application.ingestion import IngestionPipeline, IngestionResult
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider

FIXTURES_PATH = Path(__file__).parent.parent / "fixtures" / "sample_listings.json"


def _make_pipeline(
    repo: FakeListingRepository | None = None,
) -> tuple[IngestionPipeline, FakeListingRepository]:
    if repo is None:
        repo = FakeListingRepository()
    llm = FakeLLMProvider()
    embed = FakeEmbeddingProvider()
    pipeline = IngestionPipeline(llm=llm, embeddings=embed, repository=repo)
    return pipeline, repo


@pytest.mark.unit
def test_ingest_fixture_file_returns_counts() -> None:
    pipeline, _repo = _make_pipeline()
    result = pipeline.ingest_file(FIXTURES_PATH)
    assert isinstance(result, IngestionResult)
    assert result.ingested >= 1
    assert result.skipped >= 0
    assert result.total == result.ingested + result.skipped


@pytest.mark.unit
def test_ingest_stores_listings_in_repo() -> None:
    pipeline, repo = _make_pipeline()
    pipeline.ingest_file(FIXTURES_PATH)
    assert repo.count() >= 1


@pytest.mark.unit
def test_ingest_is_idempotent() -> None:
    pipeline, repo = _make_pipeline()
    r1 = pipeline.ingest_file(FIXTURES_PATH)
    r2 = pipeline.ingest_file(FIXTURES_PATH)
    # Second run should not grow the repo
    assert repo.count() == r1.ingested
    assert r2.ingested == 0
    assert r2.skipped == r1.ingested


@pytest.mark.unit
def test_ingest_single_failing_listing_is_isolated() -> None:
    """A listing that fails extraction should not abort the whole run."""

    class BrokenLLM:
        model_name: str = "broken"
        _calls: int = 0

        def complete(self, prompt: str, *, schema: type | None = None) -> object:
            self._calls += 1
            if self._calls <= 2:  # fail both attempts so ExtractionService exhausts retries
                raise ValueError("extraction failed")
            # Subsequent calls succeed with a minimal dict
            return {
                "brand": "HP",
                "model": "Envy",
                "cpu": "i5-1135G7",
                "gpu": "Iris Xe",
                "ram_gb": 8,
                "storage_gb": 256,
                "storage_type": "SSD",
                "condition": "used",
                "price_lkr": 100000.0,
                "source_url": "https://ikman.lk/2",
                "cpu_tier": "i5_11th",
                "gpu_tier": "intel_iris_xe",
                "cpu_rank": 12,
                "gpu_rank": 4,
            }

    repo = FakeListingRepository()
    pipeline = IngestionPipeline(
        llm=BrokenLLM(),  # type: ignore[arg-type]
        embeddings=FakeEmbeddingProvider(),
        repository=repo,
    )
    result = pipeline.ingest_file(FIXTURES_PATH)
    # One failed, the rest succeeded
    assert result.skipped >= 1
    assert result.ingested >= 1
