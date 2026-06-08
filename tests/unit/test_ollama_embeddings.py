"""Unit tests for the Ollama embedding adapter (stubbed client, no network)."""

from unittest.mock import MagicMock, patch

import pytest

from clasicheck.adapters.embeddings.ollama import OllamaEmbeddingAdapter


@pytest.mark.unit
def test_embed_returns_vector() -> None:
    mock_client = MagicMock()
    mock_client.embeddings.return_value = {"embedding": [0.1, 0.2, 0.3]}

    with patch("clasicheck.adapters.embeddings.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaEmbeddingAdapter(host="http://localhost:11434", model="nomic-embed-text")
        result = adapter.embed("test text")

    assert result == [0.1, 0.2, 0.3]


@pytest.mark.unit
def test_embed_many_returns_matrix() -> None:
    mock_client = MagicMock()
    mock_client.embeddings.side_effect = [
        {"embedding": [0.1, 0.2]},
        {"embedding": [0.3, 0.4]},
    ]

    with patch("clasicheck.adapters.embeddings.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaEmbeddingAdapter(host="http://localhost:11434", model="nomic-embed-text")
        result = adapter.embed_many(["text one", "text two"])

    assert result == [[0.1, 0.2], [0.3, 0.4]]


@pytest.mark.unit
def test_model_name_and_dimension() -> None:
    mock_client = MagicMock()
    mock_client.embeddings.return_value = {"embedding": [0.0] * 768}

    with patch("clasicheck.adapters.embeddings.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaEmbeddingAdapter(host="http://localhost:11434", model="nomic-embed-text")
        # Trigger dimension detection
        adapter.embed("probe")

    assert adapter.model_name == "nomic-embed-text"
    assert adapter.dimension == 768


@pytest.mark.unit
def test_embed_raises_on_client_error() -> None:
    mock_client = MagicMock()
    mock_client.embeddings.side_effect = RuntimeError("connection refused")

    with patch("clasicheck.adapters.embeddings.ollama.ollama.Client", return_value=mock_client):
        adapter = OllamaEmbeddingAdapter(host="http://localhost:11434", model="nomic-embed-text")
        with pytest.raises(RuntimeError, match="connection refused"):
            adapter.embed("test")
