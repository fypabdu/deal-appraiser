"""Unit tests for cloud LLM and embedding adapters (mocked HTTP, no real keys needed)."""

import json
from unittest.mock import MagicMock, patch

import pytest

from clasicheck.adapters.embeddings.cloud import OpenAIEmbeddingAdapter
from clasicheck.adapters.llm.gemini import GeminiLLMAdapter
from clasicheck.adapters.llm.openai import OpenAILLMAdapter

# --- OpenAI LLM ---


@pytest.mark.unit
def test_openai_complete_returns_string() -> None:
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content="Great deal!"))]
    )

    with patch("clasicheck.adapters.llm.openai.OpenAI", return_value=mock_client):
        adapter = OpenAILLMAdapter(api_key="sk-test", model="gpt-4o-mini")
        result = adapter.complete("Is this a good deal?", schema=None)

    assert result == "Great deal!"


@pytest.mark.unit
def test_openai_complete_with_schema_uses_tool_call() -> None:
    # When a schema is provided, the adapter must use function/tool calling so
    # the output is structurally guaranteed by the API, not just text-parsed.
    payload = {"brand": "Dell", "model": "XPS"}
    tool_call = MagicMock()
    tool_call.function.arguments = json.dumps(payload)
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(tool_calls=[tool_call]))]
    )

    with patch("clasicheck.adapters.llm.openai.OpenAI", return_value=mock_client):
        from clasicheck.domain.models import LaptopSpec

        adapter = OpenAILLMAdapter(api_key="sk-test", model="gpt-4o-mini")
        result = adapter.complete("Extract.", schema=LaptopSpec)

    call_kwargs = mock_client.chat.completions.create.call_args.kwargs
    assert "tools" in call_kwargs, "adapter must pass tools= for structured extraction"
    assert call_kwargs["tool_choice"] == {"type": "function", "function": {"name": "extract"}}
    assert isinstance(result, dict)
    assert result["brand"] == "Dell"


@pytest.mark.unit
def test_openai_model_name() -> None:
    with patch("clasicheck.adapters.llm.openai.OpenAI"):
        adapter = OpenAILLMAdapter(api_key="sk-test", model="gpt-4o-mini")
    assert adapter.model_name == "gpt-4o-mini"


# --- Gemini LLM ---


@pytest.mark.unit
def test_gemini_complete_returns_string() -> None:
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = MagicMock(text="Good price.")

    with patch("clasicheck.adapters.llm.gemini.genai.Client", return_value=mock_client):
        adapter = GeminiLLMAdapter(api_key="gm-test", model="gemini-1.5-flash")
        result = adapter.complete("Evaluate this listing.", schema=None)

    assert result == "Good price."


@pytest.mark.unit
def test_gemini_model_name() -> None:
    with patch("clasicheck.adapters.llm.gemini.genai.Client"):
        adapter = GeminiLLMAdapter(api_key="gm-test", model="gemini-1.5-flash")
    assert adapter.model_name == "gemini-1.5-flash"


# --- OpenAI Embeddings ---


@pytest.mark.unit
def test_openai_embed_returns_vector() -> None:
    mock_client = MagicMock()
    mock_client.embeddings.create.return_value = MagicMock(
        data=[MagicMock(embedding=[0.1, 0.2, 0.3])]
    )

    with patch("clasicheck.adapters.embeddings.cloud.OpenAI", return_value=mock_client):
        adapter = OpenAIEmbeddingAdapter(api_key="sk-test", model="text-embedding-3-small")
        result = adapter.embed("laptop specs")

    assert result == [0.1, 0.2, 0.3]


@pytest.mark.unit
def test_openai_embed_dimension() -> None:
    mock_client = MagicMock()
    mock_client.embeddings.create.return_value = MagicMock(data=[MagicMock(embedding=[0.0] * 1536)])

    with patch("clasicheck.adapters.embeddings.cloud.OpenAI", return_value=mock_client):
        adapter = OpenAIEmbeddingAdapter(api_key="sk-test", model="text-embedding-3-small")
        adapter.embed("probe")

    assert adapter.dimension == 1536
