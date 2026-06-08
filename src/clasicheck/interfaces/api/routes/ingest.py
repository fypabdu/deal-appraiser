"""Ingest endpoint: fixture file or live URL, sync and background variants."""

import threading
import uuid
from pathlib import Path
from typing import Literal

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator, model_validator

from clasicheck.application.ingestion import IngestionPipeline
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository

log = structlog.get_logger(__name__)

IngestStatus = Literal["pending", "running", "done", "failed"]


class IngestRequest(BaseModel):
    fixture_path: str | None = None
    category_url: str | None = None

    @model_validator(mode="after")
    def _exactly_one_source(self) -> "IngestRequest":
        has_path = bool(self.fixture_path)
        has_url = bool(self.category_url)
        if not has_path and not has_url:
            raise ValueError("Provide either fixture_path or category_url")
        if has_path and has_url:
            raise ValueError("Provide either fixture_path or category_url, not both")
        return self

    @field_validator("fixture_path")
    @classmethod
    def _path_must_exist(cls, v: str | None) -> str | None:
        if v is not None and not Path(v).exists():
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
    *,
    scrape_cache_dir: Path | None = None,
) -> APIRouter:
    """Return the ingest router bound to the provided service dependencies."""
    router = APIRouter()
    _jobs: dict[str, StatusResponse] = {}

    def _build_pipeline() -> IngestionPipeline:
        return IngestionPipeline(llm=llm, embeddings=embeddings, repository=repository)

    def _execute(req: IngestRequest) -> IngestResponse:
        pipeline = _build_pipeline()
        if req.fixture_path:
            result = pipeline.ingest_file(Path(req.fixture_path))
        else:
            from clasicheck.adapters.scraping.ikman import IkmanScraper

            cache_dir = scrape_cache_dir or Path("scrape_cache")
            scraper = IkmanScraper(
                str(req.category_url),
                cache_dir=cache_dir,
                delay_s=0,
            )
            result = pipeline.ingest(scraper)
        return IngestResponse(ingested=result.ingested, skipped=result.skipped, total=result.total)

    def _run_job(job_id: str, req: IngestRequest) -> None:
        _jobs[job_id] = StatusResponse(status="running")
        try:
            response = _execute(req)
            _jobs[job_id] = StatusResponse(
                status="done",
                ingested=response.ingested,
                skipped=response.skipped,
                total=response.total,
            )
            log.info("ingest.job.done", job_id=job_id, ingested=response.ingested)
        except Exception as exc:
            _jobs[job_id] = StatusResponse(status="failed", error=str(exc))
            log.error("ingest.job.failed", job_id=job_id, error=str(exc))

    @router.post("/ingest", response_model=IngestResponse)  # type: ignore[misc]
    async def ingest(req: IngestRequest) -> IngestResponse:
        log.info("api.ingest", fixture_path=req.fixture_path, category_url=req.category_url)
        return _execute(req)

    @router.post("/ingest/start", response_model=StartResponse, status_code=202)  # type: ignore[misc]
    async def ingest_start(req: IngestRequest) -> StartResponse:
        job_id = str(uuid.uuid4())
        _jobs[job_id] = StatusResponse(status="pending")
        thread = threading.Thread(target=_run_job, args=(job_id, req), daemon=True)
        thread.start()
        log.info(
            "ingest.job.started",
            job_id=job_id,
            fixture_path=req.fixture_path,
            category_url=req.category_url,
        )
        return StartResponse(job_id=job_id)

    @router.get("/ingest/status/{job_id}", response_model=StatusResponse)  # type: ignore[misc]
    async def ingest_status(job_id: str) -> StatusResponse:
        job = _jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
        return job

    return router
