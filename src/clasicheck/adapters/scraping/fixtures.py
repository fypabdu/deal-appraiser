"""Fixture scraper: loads RawListings from a JSON file for offline tests and demos."""

import json
from collections.abc import Iterator
from pathlib import Path

import structlog

from clasicheck.domain.models import RawListing

log = structlog.get_logger(__name__)


class FixtureScraper:
    """Scraper implementation that reads listings from a local JSON fixture file."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def scrape(self) -> Iterator[RawListing]:
        """Yield RawListings parsed from the JSON file. Skips malformed records."""
        raw_records: list[dict] = json.loads(self._path.read_text(encoding="utf-8"))  # type: ignore[type-arg]
        for record in raw_records:
            try:
                yield RawListing(
                    title=record.get("title", "(no title)"),
                    description=record.get("description", ""),
                    price_lkr=float(record["price_lkr"]),
                    source_url=record.get("source_url", ""),
                )
            except (KeyError, ValueError) as exc:
                log.warning("fixture.skip", path=str(self._path), error=str(exc))
