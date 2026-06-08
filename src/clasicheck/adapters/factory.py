"""Provider factory: constructs the configured LLM and embedding adapters from settings."""

from clasicheck.adapters.embeddings.ollama import OllamaEmbeddingAdapter
from clasicheck.adapters.llm.gemini import GeminiLLMAdapter
from clasicheck.adapters.llm.ollama import OllamaLLMAdapter
from clasicheck.adapters.llm.openai import OpenAILLMAdapter
from clasicheck.config import LLMProvider, Settings
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider as LLMProviderPort


def build_providers(settings: Settings) -> tuple[LLMProviderPort, EmbeddingProvider]:
    """Return (llm_provider, embedding_provider) for the configured backend.

    Raises ValueError for unsupported provider combinations.
    """
    provider = settings.llm_provider

    if provider == LLMProvider.OLLAMA:
        llm: LLMProviderPort = OllamaLLMAdapter(
            host=settings.ollama_host,
            model=settings.ollama_llm_model,
        )
        embed: EmbeddingProvider = OllamaEmbeddingAdapter(
            host=settings.ollama_host,
            model=settings.ollama_embed_model,
        )
        return llm, embed

    if provider == LLMProvider.OPENAI:
        key = settings.openai_api_key
        if key is None:
            raise ValueError("OPENAI_API_KEY is required for the openai provider")
        llm = OpenAILLMAdapter(api_key=key.get_secret_value(), model=settings.openai_llm_model)
        # Embeddings stay on Ollama so the existing ChromaDB collection (built with
        # nomic-embed-text) remains compatible without re-indexing.
        embed = OllamaEmbeddingAdapter(
            host=settings.ollama_host,
            model=settings.ollama_embed_model,
        )
        return llm, embed

    if provider == LLMProvider.GEMINI:
        key = settings.gemini_api_key
        if key is None:
            raise ValueError("GEMINI_API_KEY is required for the gemini provider")
        llm = GeminiLLMAdapter(api_key=key.get_secret_value(), model=settings.gemini_llm_model)
        # Gemini does not expose an embeddings API in the same SDK; use local Ollama embeddings.
        embed = OllamaEmbeddingAdapter(
            host=settings.ollama_host,
            model=settings.ollama_embed_model,
        )
        return llm, embed

    raise ValueError(f"Unsupported provider: {provider!r}")
