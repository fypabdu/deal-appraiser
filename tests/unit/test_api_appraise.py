"""Unit tests for the appraise API endpoint."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from clasicheck.domain.models import RawListing, Verdict
from clasicheck.domain.taxonomy import normalize_spec
from clasicheck.interfaces.api.app import create_app
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider


def _seeded_repo(n: int = 5) -> FakeListingRepository:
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


def _client() -> TestClient:
    app = create_app(
        llm_override=FakeLLMProvider(),
        embed_override=FakeEmbeddingProvider(),
        repo_override=_seeded_repo(),
    )
    return TestClient(app)


@pytest.mark.unit
def test_appraise_returns_full_payload() -> None:
    with _client() as client:
        response = client.post(
            "/appraise",
            json={
                "title": "Dell XPS 15 i7",
                "description": "used good condition",
                "price_lkr": 148000.0,
                "source_url": "https://ikman.lk/target",
            },
        )
    assert response.status_code == 200
    data = response.json()
    assert "verdict" in data
    assert data["verdict"] in [v.value for v in Verdict]
    assert "rendered_text" in data
    assert "stats" in data


@pytest.mark.unit
def test_appraise_missing_source_url_returns_422() -> None:
    # source_url is the only required field; everything else is optional.
    with _client() as client:
        response = client.post(
            "/appraise",
            json={"title": "t", "description": "d", "price_lkr": 100000},
        )
    assert response.status_code == 422


@pytest.mark.unit
def test_appraise_url_only_auto_fetches_and_returns_result() -> None:
    # When title/description/price are absent, the endpoint fetches from the URL.
    fake_listing = RawListing(
        title="Dell XPS 15 i7",
        description="used good condition",
        price_lkr=148000.0,
        source_url="https://ikman.lk/en/ad/dell-xps",
    )
    with (
        _client() as client,
        patch(
            "clasicheck.interfaces.api.routes.appraise.fetch_single_ad",
            return_value=fake_listing,
        ),
    ):
        response = client.post(
            "/appraise",
            json={"source_url": "https://ikman.lk/en/ad/dell-xps"},
        )
    assert response.status_code == 200
    assert response.json()["verdict"] in [v.value for v in Verdict]


@pytest.mark.unit
def test_appraise_url_only_returns_422_when_fetch_fails() -> None:
    with (
        _client() as client,
        patch(
            "clasicheck.interfaces.api.routes.appraise.fetch_single_ad",
            return_value=None,
        ),
    ):
        response = client.post(
            "/appraise",
            json={"source_url": "https://ikman.lk/en/ad/gone"},
        )
    assert response.status_code == 422


@pytest.mark.unit
def test_appraise_empty_store_returns_insufficient_data() -> None:
    app = create_app(
        llm_override=FakeLLMProvider(),
        embed_override=FakeEmbeddingProvider(),
        repo_override=FakeListingRepository(),  # empty
    )
    with TestClient(app) as client:
        response = client.post(
            "/appraise",
            json={
                "title": "Dell XPS 15 i7",
                "description": "used good condition",
                "price_lkr": 148000.0,
                "source_url": "https://ikman.lk/target",
            },
        )
    assert response.status_code == 200
    assert response.json()["verdict"] == Verdict.INSUFFICIENT_DATA


@pytest.mark.unit
def test_appraise_negative_price_returns_422() -> None:
    with _client() as client:
        response = client.post(
            "/appraise",
            json={
                "title": "t",
                "description": "d",
                "price_lkr": -1.0,
                "source_url": "https://x.com",
            },
        )
    assert response.status_code == 422
