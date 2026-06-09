"""Unit tests for the ingest API endpoint."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clasicheck.interfaces.api.app import create_app
from tests.fakes import FakeEmbeddingProvider, FakeListingRepository, FakeLLMProvider

FIXTURES_PATH = Path(__file__).parent.parent / "fixtures" / "sample_listings.json"


def _client(repo: FakeListingRepository | None = None) -> TestClient:
    return TestClient(
        create_app(
            llm_override=FakeLLMProvider(),
            embed_override=FakeEmbeddingProvider(),
            repo_override=repo or FakeListingRepository(),
        )
    )


@pytest.mark.unit
def test_ingest_returns_counts() -> None:
    with _client() as client:
        response = client.post(
            "/ingest",
            json={"fixture_path": str(FIXTURES_PATH)},
        )
    assert response.status_code == 200
    data = response.json()
    assert "ingested" in data
    assert "skipped" in data
    assert data["ingested"] >= 0


@pytest.mark.unit
def test_ingest_missing_path_returns_422() -> None:
    with _client() as client:
        response = client.post("/ingest", json={})
    assert response.status_code == 422


@pytest.mark.unit
def test_ingest_nonexistent_file_returns_422() -> None:
    with _client() as client:
        response = client.post("/ingest", json={"fixture_path": "/no/such/file.json"})
    assert response.status_code == 422


@pytest.mark.unit
def test_ingest_start_returns_job_id() -> None:
    with _client() as client:
        response = client.post(
            "/ingest/start",
            json={"fixture_path": str(FIXTURES_PATH)},
        )
    assert response.status_code == 202
    assert "job_id" in response.json()


@pytest.mark.unit
def test_ingest_status_unknown_job_returns_404() -> None:
    with _client() as client:
        response = client.get("/ingest/status/no-such-job")
    assert response.status_code == 404


@pytest.mark.unit
def test_ingest_status_reaches_done() -> None:
    import time

    with _client() as client:
        start = client.post(
            "/ingest/start",
            json={"fixture_path": str(FIXTURES_PATH)},
        )
        job_id = start.json()["job_id"]
        # Poll until done (fake providers are instant, should finish quickly)
        for _ in range(20):
            status = client.get(f"/ingest/status/{job_id}")
            assert status.status_code == 200
            if status.json()["status"] == "done":
                break
            time.sleep(0.1)
        data = status.json()
    assert data["status"] == "done"
    assert data["ingested"] >= 0


@pytest.mark.unit
def test_ingest_neither_path_nor_url_returns_422() -> None:
    with _client() as client:
        response = client.post("/ingest", json={})
    assert response.status_code == 422


@pytest.mark.unit
def test_ingest_both_path_and_url_returns_422() -> None:
    with _client() as client:
        response = client.post(
            "/ingest",
            json={"fixture_path": str(FIXTURES_PATH), "category_url": "https://ikman.lk/en/ads"},
        )
    assert response.status_code == 422


@pytest.mark.unit
def test_ingest_category_url_triggers_scraper_path(tmp_path: Path) -> None:
    import httpx
    import respx

    from tests.fixtures.html import AD_HTML, SERP_HTML

    _EMPTY_SERP = (
        '<html><body><script>window.initialData = {"serp":{"ads":{"type":"Success",'
        '"data":{"ads":[],"topAds":[],"paginationData":{"total":0,"pageSize":25,'
        '"activePage":2,"pageButtons":1}}}},'
        '"adDetail":{"type":"NotAsked"},"translations":{"type":"NotAsked"}};</script></body></html>'
    )
    serp_p1 = "https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&buy_now=0&urgent=0&page=1&enum.item_type=laptop"
    serp_p2 = "https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&buy_now=0&urgent=0&page=2&enum.item_type=laptop"

    with respx.mock:
        respx.get(serp_p1).mock(return_value=httpx.Response(200, text=SERP_HTML))
        # Scraper always tries the next page; return empty to stop pagination.
        respx.get(serp_p2).mock(return_value=httpx.Response(200, text=_EMPTY_SERP))
        # Mock all 3 ad detail pages present in the SERP fixture.
        for slug in (
            "dell-i5-8th-gen-for-sale-colombo",
            "hp-pavilion-old-for-sale-kandy",
            "old-laptop-2021-for-sale-gampaha",
        ):
            respx.get(f"https://ikman.lk/en/ad/{slug}").mock(
                return_value=httpx.Response(200, text=AD_HTML)
            )

        app = create_app(
            llm_override=FakeLLMProvider(),
            embed_override=FakeEmbeddingProvider(),
            repo_override=FakeListingRepository(),
            scrape_cache_dir=tmp_path,
        )
        with TestClient(app) as client:
            response = client.post(
                "/ingest",
                json={"category_url": serp_p1},
            )
    assert response.status_code == 200
    data = response.json()
    assert "ingested" in data
