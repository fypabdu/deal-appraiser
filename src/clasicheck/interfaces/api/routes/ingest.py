"""Ingest endpoint: synchronous and background variants with status polling."""

import threading
import uuid
from pathlib import Path
from typing import Literal

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from clasicheck.application.ingestion import IngestionPipeline
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)

IngestStatus = Literal["pending", "running", "done", "failed"]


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


class StartResponse(BaseModel):
    job_id: str


class StatusResponse(BaseModel):
    status: IngestStatus
    ingested: int = 0
    skipped: int = 0
    total: int = 0
    error: str | None = None


def make_ingest_router(
    llm: LLMProvider,
    embeddings: EmbeddingProvider,
    repository: ListingRepository,
) -> APIRouter:
    """Return the ingest router bound to the provided service dependencies."""
    router = APIRouter()
    _jobs: dict[str, StatusResponse] = {}

    def _run_job(job_id: str, path: Path) -> None:
        _jobs[job_id] = StatusResponse(status="running")
        try:
            pipeline = IngestionPipeline(llm=llm, embeddings=embeddings, repository=repository)
            result = pipeline.ingest_file(path)
            _jobs[job_id] = StatusResponse(
                status="done",
                ingested=result.ingested,
                skipped=result.skipped,
                total=result.total,
            )
            log.info("ingest.job.done", job_id=job_id, ingested=result.ingested)
        except Exception as exc:
            _jobs[job_id] = StatusResponse(status="failed", error=str(exc))
            log.error("ingest.job.failed", job_id=job_id, error=str(exc))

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

    @router.post("/ingest/start", response_model=StartResponse, status_code=202)  # type: ignore[misc]
    async def ingest_start(req: IngestRequest) -> StartResponse:
        job_id = str(uuid.uuid4())
        _jobs[job_id] = StatusResponse(status="pending")
        thread = threading.Thread(
            target=_run_job, args=(job_id, Path(req.fixture_path)), daemon=True
        )
        thread.start()
        log.info("ingest.job.started", job_id=job_id, path=req.fixture_path)
        return StartResponse(job_id=job_id)

    @router.get("/ingest/status/{job_id}", response_model=StatusResponse)  # type: ignore[misc]
    async def ingest_status(job_id: str) -> StatusResponse:
        job = _jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
        return job

    return router
