import pytest

from clasicheck.config import LLMProvider, Settings


@pytest.mark.unit
def test_defaults_load(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Disable .env so a local file with LLM_PROVIDER=openai does not override defaults.
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.llm_provider == LLMProvider.OLLAMA
    assert settings.ollama_host == "http://localhost:11434"
    assert settings.chroma_path == "./chroma_data"
    assert settings.retrieval_top_k == 10


@pytest.mark.unit
def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OLLAMA_HOST", "http://10.0.0.1:11434")
    monkeypatch.setenv("RETRIEVAL_TOP_K", "20")
    settings = Settings()
    assert settings.ollama_host == "http://10.0.0.1:11434"
    assert settings.retrieval_top_k == 20


@pytest.mark.unit
def test_cloud_provider_missing_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    # Disable .env loading so a local .env file cannot supply the key.
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.unit
def test_gemini_provider_missing_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        Settings(_env_file=None)  # type: ignore[call-arg]


@pytest.mark.unit
def test_cloud_provider_with_key_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    settings = Settings()
    assert settings.llm_provider == LLMProvider.OPENAI
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "sk-test"
