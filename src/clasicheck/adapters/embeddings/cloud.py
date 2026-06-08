"""Cloud embedding adapter: OpenAI text-embedding models behind EmbeddingProvider."""

import time

import structlog
from openai import OpenAI

log = structlog.get_logger(__name__)


class OpenAIEmbeddingAdapter:
    """EmbeddingProvider implementation backed by the OpenAI embeddings API."""

    def __init__(self, *, api_key: str, model: str) -> None:
        self._model = model
        self._client = OpenAI(api_key=api_key)
        self._dimension: int | None = None

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            raise RuntimeError("dimension unknown until embed() has been called at least once")
        return self._dimension

    def embed(self, text: str) -> list[float]:
        start = time.monotonic()
        log.debug("embedding.start", model=self._model, input_len=len(text))
        try:
            response = self._client.embeddings.create(model=self._model, input=text)
            vector: list[float] = response.data[0].embedding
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
        return [self.embed(t) for t in texts]
