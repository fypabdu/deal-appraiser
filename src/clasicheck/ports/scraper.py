"""Scraper port: vendor-neutral interface for listing sources."""

from collections.abc import Iterator
from typing import Protocol, runtime_checkable

from clasicheck.domain.models import RawListing


@runtime_checkable
class Scraper(Protocol):
    """Interface for listing scrapers. Each call to scrape yields RawListing items."""

    def scrape(self) -> Iterator[RawListing]:
        """Yield raw listings from the source. Must be re-entrant."""
        ...
