"""Unit tests for the provider factory."""

from unittest.mock import patch

import pytest

from clasicheck.adapters.embeddings.ollama import OllamaEmbeddingAdapter
from clasicheck.adapters.factory import build_providers
from clasicheck.adapters.llm.gemini import GeminiLLMAdapter
from clasicheck.adapters.llm.ollama import OllamaLLMAdapter
from clasicheck.adapters.llm.openai import OpenAILLMAdapter
from clasicheck.config import Settings


@pytest.mark.unit
def test_factory_ollama_returns_ollama_adapters(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    settings = Settings()
    with patch("clasicheck.adapters.embeddings.ollama.ollama.Client"):
        with patch("clasicheck.adapters.llm.ollama.ollama.Client"):
            llm, embed = build_providers(settings)
    assert isinstance(llm, OllamaLLMAdapter)
    assert isinstance(embed, OllamaEmbeddingAdapter)


@pytest.mark.unit
def test_factory_openai_uses_openai_llm_and_ollama_embed(monkeypatch: pytest.MonkeyPatch) -> None:
    # Per the architecture: reasoning LLM is cloud, embeddings stay local so the
    # ChromaDB collection remains valid regardless of which LLM provider is active.
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    settings = Settings()
    with patch("clasicheck.adapters.llm.openai.OpenAI"):
        with patch("clasicheck.adapters.embeddings.ollama.ollama.Client"):
            llm, embed = build_providers(settings)
    assert isinstance(llm, OpenAILLMAdapter)
    assert isinstance(embed, OllamaEmbeddingAdapter)


@pytest.mark.unit
def test_factory_gemini_returns_gemini_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-test")
    settings = Settings()
    with patch("clasicheck.adapters.llm.gemini.genai.Client"):
        with patch("clasicheck.adapters.embeddings.ollama.ollama.Client"):
            llm, embed = build_providers(settings)
    assert isinstance(llm, GeminiLLMAdapter)
    # Gemini uses Ollama for embeddings (local embed model)
    assert isinstance(embed, OllamaEmbeddingAdapter)


@pytest.mark.unit
def test_factory_model_names_match_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_LLM_MODEL", "mistral")
    monkeypatch.setenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
    settings = Settings()
    with patch("clasicheck.adapters.embeddings.ollama.ollama.Client"):
        with patch("clasicheck.adapters.llm.ollama.ollama.Client"):
            llm, embed = build_providers(settings)
    assert llm.model_name == "mistral"
    assert embed.model_name == "nomic-embed-text"
