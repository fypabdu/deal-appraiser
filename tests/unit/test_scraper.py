"""Unit tests for the scraper port, ikman adapter, and fixture loader."""

from pathlib import Path

import pytest

from clasicheck.adapters.scraping.fixtures import FixtureScraper
from clasicheck.domain.models import RawListing
from clasicheck.ports.scraper import Scraper

FIXTURES_PATH = Path(__file__).parent.parent / "fixtures" / "sample_listings.json"


@pytest.mark.unit
def test_fixture_scraper_satisfies_protocol() -> None:
    scraper: Scraper = FixtureScraper(FIXTURES_PATH)
    assert isinstance(scraper, Scraper)


@pytest.mark.unit
def test_fixture_scraper_yields_raw_listings() -> None:
    scraper = FixtureScraper(FIXTURES_PATH)
    listings = list(scraper.scrape())
    assert len(listings) >= 20
    assert all(isinstance(item, RawListing) for item in listings)


@pytest.mark.unit
def test_fixture_scraper_fields_populated() -> None:
    scraper = FixtureScraper(FIXTURES_PATH)
    listing = next(iter(scraper.scrape()))
    assert listing.title
    assert listing.description
    assert listing.price_lkr > 0
    assert listing.source_url.startswith("http")


@pytest.mark.unit
def test_fixture_scraper_missing_price_skipped(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('[{"title": "test", "description": "desc", "source_url": "https://x.com"}]')
    scraper = FixtureScraper(bad)
    listings = list(scraper.scrape())
    assert listings == []


@pytest.mark.unit
def test_fixture_scraper_missing_title_uses_fallback(tmp_path: Path) -> None:
    data = tmp_path / "data.json"
    data.write_text(
        '[{"description": "some specs", "price_lkr": 100000, "source_url": "https://x.com"}]'
    )
    scraper = FixtureScraper(data)
    listings = list(scraper.scrape())
    assert len(listings) == 1
    assert listings[0].title == "(no title)"
