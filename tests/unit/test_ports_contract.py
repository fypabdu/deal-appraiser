"""Contract tests: any LLMProvider or EmbeddingProvider implementation must pass these."""

import pytest

from clasicheck.domain.models import LaptopSpec
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from tests.fakes import FakeEmbeddingProvider, FakeLLMProvider

# --- LLM contract ---


@pytest.mark.unit
def test_llm_fake_satisfies_protocol() -> None:
    provider: LLMProvider = FakeLLMProvider()
    assert isinstance(provider, LLMProvider)


@pytest.mark.unit
def test_llm_complete_returns_string(fake_llm: FakeLLMProvider) -> None:
    result = fake_llm.complete("Tell me about this laptop.", schema=None)
    assert isinstance(result, str)
    assert len(result) > 0


@pytest.mark.unit
def test_llm_complete_with_schema_returns_dict(fake_llm: FakeLLMProvider) -> None:
    result = fake_llm.complete("Extract specs.", schema=LaptopSpec)
    assert isinstance(result, dict)


@pytest.mark.unit
def test_llm_model_name_is_string(fake_llm: FakeLLMProvider) -> None:
    assert isinstance(fake_llm.model_name, str)


# --- Embedding contract ---


@pytest.mark.unit
def test_embedding_fake_satisfies_protocol() -> None:
    provider: EmbeddingProvider = FakeEmbeddingProvider()
    assert isinstance(provider, EmbeddingProvider)


@pytest.mark.unit
def test_embedding_embed_returns_vector(fake_embed: FakeEmbeddingProvider) -> None:
    vector = fake_embed.embed("a laptop with i7 and 16GB RAM")
    assert isinstance(vector, list)
    assert all(isinstance(v, float) for v in vector)
    assert len(vector) == fake_embed.dimension


@pytest.mark.unit
def test_embedding_embed_many_returns_matrix(fake_embed: FakeEmbeddingProvider) -> None:
    texts = ["laptop one", "laptop two", "laptop three"]
    matrix = fake_embed.embed_many(texts)
    assert len(matrix) == 3
    assert all(len(row) == fake_embed.dimension for row in matrix)


@pytest.mark.unit
def test_embedding_model_name_is_string(fake_embed: FakeEmbeddingProvider) -> None:
    assert isinstance(fake_embed.model_name, str)


@pytest.mark.unit
def test_embedding_dimension_is_positive(fake_embed: FakeEmbeddingProvider) -> None:
    assert fake_embed.dimension > 0


# --- Fixtures ---


@pytest.fixture
def fake_llm() -> FakeLLMProvider:
    return FakeLLMProvider()


@pytest.fixture
def fake_embed() -> FakeEmbeddingProvider:
    return FakeEmbeddingProvider()
