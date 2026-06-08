"""Unit tests for the dashboard web page."""

import pytest
from fastapi.testclient import TestClient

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


@pytest.mark.unit
def test_dashboard_page_renders() -> None:
    with _client() as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


@pytest.mark.unit
def test_dashboard_page_contains_form() -> None:
    with _client() as client:
        response = client.get("/")
    assert b"<form" in response.content or b"appraise" in response.content.lower()


@pytest.mark.unit
def test_dashboard_page_contains_insufficient_data_hook() -> None:
    # The JS must handle insufficient_data to show the thin-market banner.
    with _client() as client:
        response = client.get("/")
    assert b"insufficient_data" in response.content
