"""Ingestion pipeline: scrape, extract, embed, and upsert listings."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import structlog

from clasicheck.adapters.scraping.fixtures import FixtureScraper
from clasicheck.application.extraction import ExtractionError, ExtractionService
from clasicheck.ports.embeddings import EmbeddingProvider
from clasicheck.ports.llm import LLMProvider
from clasicheck.ports.repository import ListingRepository
from clasicheck.ports.scraper import Scraper

log = structlog.get_logger(__name__)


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
    ) -> None:
        self._extractor = ExtractionService(llm=llm)
        self._embeddings = embeddings
        self._repo = repository

    def ingest_file(self, path: Path) -> IngestionResult:
        """Ingest listings from a JSON fixture file. Idempotent by content hash."""
        scraper: Scraper = FixtureScraper(path)
        return self._run(scraper)

    def ingest(self, scraper: Scraper) -> IngestionResult:
        """Ingest listings from any Scraper implementation."""
        return self._run(scraper)

    def _run(self, scraper: Scraper) -> IngestionResult:
        ingested = 0
        skipped = 0
        log.info("ingestion.start")

        for raw in scraper.scrape():
            listing_id = _content_hash(f"{raw.source_url}:{raw.title}:{raw.price_lkr}")

            # ChromaDB and fake both dedupe by ID; no pre-check needed.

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
                skipped += 1
                continue

            embedding = self._embeddings.embed(spec.model_dump_json())

            # Check if already present by attempting a count before and after.
            count_before = self._repo.count()
            self._repo.upsert(listing_id, spec, embedding)
            count_after = self._repo.count()

            if count_after > count_before:
                ingested += 1
                log.info("ingestion.stored", listing_id=listing_id)
            else:
                skipped += 1
                log.debug("ingestion.duplicate", listing_id=listing_id)

        log.info("ingestion.done", ingested=ingested, skipped=skipped)
        return IngestionResult(ingested=ingested, skipped=skipped)
