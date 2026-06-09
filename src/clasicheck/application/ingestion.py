"""Ingestion pipeline: scrape, extract, embed, and upsert listings."""

import hashlib
import threading
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import structlog

from clasicheck.adapters.scraping.fixtures import FixtureScraper
from clasicheck.application.extraction import ExtractionError, ExtractionService
from clasicheck.domain.models import RawListing
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository
from clasicheck.ports.scraper import Scraper

log = structlog.get_logger(__name__)

_DEFAULT_WORKERS = 4


@dataclass
class IngestionResult:
    """Summary counts from a completed ingestion run."""

    ingested: int
    skipped: int

    @property
    def total(self) -> int:
        return self.ingested + self.skipped


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class IngestionPipeline:
    """Orchestrates scrape, extract, embed, and upsert for a source of listings."""

    def __init__(
        self,
        *,
        llm: LLMProvider,
        embeddings: EmbeddingProvider,
        repository: ListingRepository,
        workers: int = _DEFAULT_WORKERS,
    ) -> None:
        self._extractor = ExtractionService(llm=llm)
        self._embeddings = embeddings
        self._repo = repository
        self._workers = workers
        # Serialise ChromaDB writes -- reads (count) are fine concurrent.
        self._upsert_lock = threading.Lock()

    def ingest_file(self, path: Path) -> IngestionResult:
        """Ingest listings from a JSON fixture file. Idempotent by content hash."""
        scraper: Scraper = FixtureScraper(path)
        return self._run(scraper)

    def ingest(self, scraper: Scraper) -> IngestionResult:
        """Ingest listings from any Scraper implementation."""
        return self._run(scraper)

    # ------------------------------------------------------------------ private

    def _process_one(self, listing_id: str, raw: RawListing) -> str:
        """Extract, embed, and upsert a single listing. Returns 'ingested' or 'skipped'."""
        try:
            spec = self._extractor.extract(
                title=raw.title,
                description=raw.description,
                price_lkr=raw.price_lkr,
                source_url=raw.source_url,
                listed_at=raw.listed_at,
            )
        except ExtractionError as exc:
            log.warning("ingestion.skip", listing_id=listing_id, error=str(exc))
            return "skipped"

        embedding = self._embeddings.embed(spec.model_dump_json())

        with self._upsert_lock:
            count_before = self._repo.count()
            self._repo.upsert(listing_id, spec, embedding)
            count_after = self._repo.count()

        if count_after > count_before:
            log.info("ingestion.stored", listing_id=listing_id)
            return "ingested"
        log.debug("ingestion.duplicate", listing_id=listing_id)
        return "skipped"

    def _run(self, scraper: Scraper) -> IngestionResult:
        ingested = 0
        skipped = 0
        log.info("ingestion.start", workers=self._workers)

        # Scraping stays serial (ikman rate-limiting lives in the scraper).
        # Extract + embed + upsert run in a thread pool so multiple ads are
        # processed concurrently while the scraper fetches the next one.
        pending: list[Future[str]] = []
        with ThreadPoolExecutor(max_workers=self._workers) as pool:
            for raw in scraper.scrape():
                listing_id = _content_hash(f"{raw.source_url}:{raw.title}:{raw.price_lkr}")
                pending.append(pool.submit(self._process_one, listing_id, raw))

            for future in as_completed(pending):
                result = future.result()
                if result == "ingested":
                    ingested += 1
                else:
                    skipped += 1

        log.info("ingestion.done", ingested=ingested, skipped=skipped)
        return IngestionResult(ingested=ingested, skipped=skipped)
