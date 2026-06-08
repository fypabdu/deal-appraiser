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
