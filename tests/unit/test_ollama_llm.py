"""Unit tests for the Ollama chat adapter (stubbed client, no network)."""

import json
from unittest.mock import MagicMock, patch

import pytest

from clasicheck.adapters.llm.ollama import OllamaLLMAdapter


@pytest.mark.unit
def test_complete_returns_string() -> None:
    mock_client = MagicMock()
    mock_client.chat.return_value = {"message": {"content": "This is a good deal."}}

    with patch("clasicheck.adapters.llm.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaLLMAdapter(host="http://localhost:11434", model="llama3.1")
        result = adapter.complete("Is this a good deal?", schema=None)

    assert result == "This is a good deal."


@pytest.mark.unit
def test_complete_with_schema_passes_json_format() -> None:
    # llama3.1 wraps JSON responses in markdown fences unless format="json" is
    # passed. Verify the adapter sends format="json" when a schema is given.
    from clasicheck.domain.models import LaptopSpec

    mock_client = MagicMock()
    mock_client.chat.return_value = {"message": {"content": '{"brand": "Dell"}'}}

    with patch("clasicheck.adapters.llm.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaLLMAdapter(host="http://localhost:11434", model="llama3.1")
        adapter.complete("Extract specs.", schema=LaptopSpec)

    _call_kwargs = mock_client.chat.call_args
    assert _call_kwargs.kwargs.get("format") == "json"


@pytest.mark.unit
def test_complete_with_schema_returns_dict() -> None:
    from clasicheck.domain.models import LaptopSpec

    payload = {
        "brand": "Dell",
        "model": "XPS 13",
        "cpu": "i7-1185G7",
        "gpu": "Iris Xe",
        "ram_gb": 16,
        "storage_gb": 512,
        "storage_type": "SSD",
        "condition": "used",
        "price_lkr": 150000,
        "source_url": "https://example.com",
        "cpu_tier": "i7_11th",
        "gpu_tier": "intel_iris_xe",
        "cpu_rank": 14,
        "gpu_rank": 4,
    }
    mock_client = MagicMock()
    mock_client.chat.return_value = {"message": {"content": json.dumps(payload)}}

    with patch("clasicheck.adapters.llm.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaLLMAdapter(host="http://localhost:11434", model="llama3.1")
        result = adapter.complete("Extract specs.", schema=LaptopSpec)

    assert isinstance(result, dict)
    assert result["brand"] == "Dell"


@pytest.mark.unit
def test_model_name_property() -> None:
    mock_client = MagicMock()
    with patch("clasicheck.adapters.llm.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaLLMAdapter(host="http://localhost:11434", model="llama3.1")
    assert adapter.model_name == "llama3.1"


@pytest.mark.unit
def test_complete_raises_on_client_error() -> None:
    mock_client = MagicMock()
    mock_client.chat.side_effect = RuntimeError("model not found")

    with patch("clasicheck.adapters.llm.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaLLMAdapter(host="http://localhost:11434", model="llama3.1")
        with pytest.raises(RuntimeError, match="model not found"):
            adapter.complete("hello", schema=None)


@pytest.mark.unit
def test_complete_with_invalid_json_raises() -> None:
    from clasicheck.domain.models import LaptopSpec

    mock_client = MagicMock()
    mock_client.chat.return_value = {"message": {"content": "not valid json {"}}

    with patch("clasicheck.adapters.llm.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaLLMAdapter(host="http://localhost:11434", model="llama3.1")
        with pytest.raises(ValueError, match="JSON"):
            adapter.complete("Extract specs.", schema=LaptopSpec)


@pytest.mark.unit
def test_complete_with_none_content_raises_value_error_not_type_error() -> None:
    # Ollama can return content=None on some error paths; without a guard this
    # becomes a TypeError from json.loads(None) which bypasses ExtractionService
    # retry logic (which only catches ValueError/KeyError).
    from clasicheck.domain.models import LaptopSpec

    mock_client = MagicMock()
    mock_client.chat.return_value = {"message": {"content": None}}

    with patch("clasicheck.adapters.llm.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaLLMAdapter(host="http://localhost:11434", model="llama3.1")
        with pytest.raises(ValueError):
            adapter.complete("Extract specs.", schema=LaptopSpec)
