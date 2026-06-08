"""Ollama embedding adapter: wraps the ollama client behind EmbeddingProvider."""

import time

import ollama
import structlog

log = structlog.get_logger(__name__)


class OllamaEmbeddingAdapter:
    """EmbeddingProvider implementation backed by a local Ollama instance."""

    def __init__(self, *, host: str, model: str) -> None:
        self._model = model
        self._client = ollama.Client(host=host)
        self._dimension: int | None = None

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            raise RuntimeError("dimension is unknown until embed() has been called at least once")
        return self._dimension

    def embed(self, text: str) -> list[float]:
        """Return a single embedding vector. Logs timing and input length."""
        start = time.monotonic()
        log.debug("embedding.start", model=self._model, input_len=len(text))
        try:
            response = self._client.embeddings(model=self._model, prompt=text)
            vector: list[float] = response["embedding"]
            self._dimension = len(vector)
            elapsed = time.monotonic() - start
            log.debug(
                "embedding.done",
                model=self._model,
                dimension=self._dimension,
                elapsed_s=round(elapsed, 3),
            )
            return vector
        except Exception:
            log.exception("embedding.error", model=self._model)
            raise

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per text, in the same order."""
        return [self.embed(t) for t in texts]
