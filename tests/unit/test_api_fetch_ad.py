"""Unit tests for the /fetch-ad endpoint."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from clasicheck.domain.models import RawListing
from clasicheck.interfaces.api.app import create_app
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider


def _client() -> TestClient:
    return TestClient(
        create_app(
            llm_override=FakeLLMProvider(),
            embed_override=FakeEmbeddingProvider(),
            repo_override=FakeListingRepository(),
        )
    )


_FAKE_LISTING = RawListing(
    title="Asus Tuf A15 RTX 2050",
    description="Rtx2050, 8GB Ram, 512 SSD",
    price_lkr=125000.0,
    source_url="https://ikman.lk/en/ad/asus-tuf-a15",
)


@pytest.mark.unit
def test_fetch_ad_returns_listing_fields() -> None:
    with (
        _client() as client,
        patch(
            "clasicheck.interfaces.api.routes.fetch_ad.fetch_single_ad",
            return_value=_FAKE_LISTING,
        ),
    ):
        resp = client.get("/fetch-ad", params={"url": "https://ikman.lk/en/ad/asus-tuf-a15"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["title"] == "Asus Tuf A15 RTX 2050"
    assert data["price_lkr"] == 125000.0
    assert data["source_url"] == "https://ikman.lk/en/ad/asus-tuf-a15"


@pytest.mark.unit
def test_fetch_ad_returns_422_when_fetch_fails() -> None:
    with (
        _client() as client,
        patch(
            "clasicheck.interfaces.api.routes.fetch_ad.fetch_single_ad",
            return_value=None,
        ),
    ):
        resp = client.get("/fetch-ad", params={"url": "https://ikman.lk/en/ad/gone"})
    assert resp.status_code == 422


@pytest.mark.unit
def test_fetch_ad_missing_url_param_returns_422() -> None:
    with _client() as client:
        resp = client.get("/fetch-ad")
    assert resp.status_code == 422
