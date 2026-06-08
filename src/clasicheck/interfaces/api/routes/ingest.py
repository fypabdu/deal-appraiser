"""Ingest endpoint: trigger ingestion from a fixture file and return counts."""

from pathlib import Path

import structlog
from fastapi import APIRouter
from pydantic import BaseModel, field_validator

from clasicheck.application.ingestion import IngestionPipeline
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)


class IngestRequest(BaseModel):
    fixture_path: str

    @field_validator("fixture_path")
    @classmethod
    def _path_must_exist(cls, v: str) -> str:
        if not Path(v).exists():
            raise ValueError(f"File not found: {v}")
        return v


class IngestResponse(BaseModel):
    ingested: int
    skipped: int
    total: int


def make_ingest_router(
    llm: LLMProvider,
    embeddings: EmbeddingProvider,
    repository: ListingRepository,
) -> APIRouter:
    """Return the ingest router bound to the provided service dependencies."""
    router = APIRouter()

    @router.post("/ingest", response_model=IngestResponse)  # type: ignore[misc]
    async def ingest(req: IngestRequest) -> IngestResponse:
        log.info("api.ingest", path=req.fixture_path)
        pipeline = IngestionPipeline(llm=llm, embeddings=embeddings, repository=repository)
        result = pipeline.ingest_file(Path(req.fixture_path))
        return IngestResponse(
            ingested=result.ingested,
            skipped=result.skipped,
            total=result.total,
        )

    return router
