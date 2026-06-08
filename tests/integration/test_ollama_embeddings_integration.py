"""Integration tests for OllamaEmbeddingAdapter -- requires a running Ollama instance."""

import pytest

from clasicheck.adapters.embeddings.ollama import OllamaEmbeddingAdapter
from clasicheck.config import Settings


@pytest.mark.integration
def test_embed_real_vector() -> None:
    settings = Settings()
    adapter = OllamaEmbeddingAdapter(host=settings.ollama_host, model=settings.ollama_embed_model)
    vector = adapter.embed("Dell XPS 15 Intel i7 16GB RAM 512GB SSD")
    assert len(vector) > 0
    assert all(isinstance(v, float) for v in vector)


@pytest.mark.integration
def test_embed_many_consistent_dimension() -> None:
    settings = Settings()
    adapter = OllamaEmbeddingAdapter(host=settings.ollama_host, model=settings.ollama_embed_model)
    texts = ["laptop one", "laptop two"]
    matrix = adapter.embed_many(texts)
    assert len(matrix) == 2
    assert len(matrix[0]) == len(matrix[1])
