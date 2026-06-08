"""Unit tests for the FastAPI app skeleton."""

import pytest
from fastapi.testclient import TestClient

from clasicheck.interfaces.api.app import create_app


@pytest.mark.unit
def test_health_returns_ok() -> None:
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.unit
def test_health_includes_version() -> None:
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/health")
    assert "version" in response.json()
