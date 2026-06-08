"""Tests that retrieval settings from the environment flow through to the graph."""

import pytest
from fastapi.testclient import TestClient

from clasicheck.config import Settings
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.interfaces.api.app import create_app
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider


def _repo_with_n_listings(n: int) -> FakeListingRepository:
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
            price_lkr=130000.0 + i * 10000,
            source_url=f"https://ikman.lk/{i}",
        )
        repo.upsert(f"id-{i}", spec, embed.embed(spec.model_dump_json()))
    return repo


@pytest.mark.unit
def test_min_comparables_2_allows_two_comparable_verdict(monkeypatch: pytest.MonkeyPatch) -> None:
    # Default min is 3; lower it to 2 so a repo with 2 listings produces a real verdict.
    monkeypatch.setenv("RETRIEVAL_MIN_COMPARABLES", "2")
    settings = Settings()
    app = create_app(
        settings=settings,
        llm_override=FakeLLMProvider(),
        embed_override=FakeEmbeddingProvider(),
        repo_override=_repo_with_n_listings(2),
    )
    with TestClient(app) as client:
        response = client.post(
            "/appraise",
            json={
                "title": "t",
                "description": "d",
                "price_lkr": 148000.0,
                "source_url": "https://ikman.lk/target",
            },
        )
    assert response.status_code == 200
    assert response.json()["verdict"] != "insufficient_data"


@pytest.mark.unit
def test_min_comparables_default_rejects_two_listing_store(monkeypatch: pytest.MonkeyPatch) -> None:
    # Default min is 3; with only 2 listings the graph exhausts retries.
    monkeypatch.delenv("RETRIEVAL_MIN_COMPARABLES", raising=False)
    settings = Settings()
    app = create_app(
        settings=settings,
        llm_override=FakeLLMProvider(),
        embed_override=FakeEmbeddingProvider(),
        repo_override=_repo_with_n_listings(2),
    )
    with TestClient(app) as client:
        response = client.post(
            "/appraise",
            json={
                "title": "t",
                "description": "d",
                "price_lkr": 148000.0,
                "source_url": "https://ikman.lk/target",
            },
        )
    assert response.status_code == 200
    assert response.json()["verdict"] == "insufficient_data"
