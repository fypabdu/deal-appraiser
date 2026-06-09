"""Application configuration loaded from environment variables."""

from enum import StrEnum
from typing import Any

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from clasicheck.observability import TracingProvider


class LLMProvider(StrEnum):
    OLLAMA = "ollama"
    OPENAI = "openai"
    GEMINI = "gemini"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Provider selection
    llm_provider: LLMProvider = LLMProvider.OLLAMA

    # Ollama
    ollama_host: str = "http://localhost:11434"
    ollama_llm_model: str = "llama3.1"
    ollama_embed_model: str = "nomic-embed-text"

    # Cloud keys (optional, required only when the matching provider is selected)
    openai_api_key: SecretStr | None = None
    openai_llm_model: str = "gpt-4o-mini"

    gemini_api_key: SecretStr | None = None
    gemini_llm_model: str = "gemini-1.5-flash"

    # Storage
    chroma_path: str = "./chroma_data"

    # Retrieval
    retrieval_top_k: int = 10
    retrieval_min_comparables: int = 3

    # Logging
    log_level: str = "INFO"
    log_json: bool = False
    log_dir: str = "./logs"  # set to empty string to disable file logging

    # Observability (optional tracing)
    trace_provider: TracingProvider = TracingProvider.NONE
    langchain_api_key: SecretStr | None = None
    langchain_project: str = "clasicheck"
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None

    @model_validator(mode="after")
    def _require_cloud_keys(self) -> "Settings":
        if self.llm_provider == LLMProvider.OPENAI and not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required when llm_provider=openai")
        if self.llm_provider == LLMProvider.GEMINI and not self.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required when llm_provider=gemini")
        return self

    def model_post_init(self, __context: Any) -> None:
        pass
