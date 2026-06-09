"""Unit tests for the ikman.lk scraper using HTML fixture stubs (no network)."""

import json
from pathlib import Path

import httpx
import pytest
import respx

from clasicheck.adapters.scraping.ikman import (
    IkmanScraper,
    _parse_init_data,
    fetch_single_ad,
    oid_to_date,
)
from clasicheck.domain.models import RawListing
from clasicheck.ports.scraper import Scraper

SERP_HTML = (Path(__file__).parent.parent / "fixtures" / "html" / "ikman_serp.html").read_text()
AD_HTML = (Path(__file__).parent.parent / "fixtures" / "html" / "ikman_ad.html").read_text()

CATEGORY_URL = "https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&buy_now=0&urgent=0&page=1&enum.item_type=laptop"
AD_URL = "https://ikman.lk/en/ad/dell-i5-8th-gen-for-sale-colombo"


@pytest.mark.unit
def test_parse_init_data_handles_unbalanced_brace_in_string() -> None:
    # An unbalanced "{" in a JSON string value causes the brace-counting parser
    # to consume too far and produce wrong output or garbage. A proper JSON
    # decoder must be used instead of brace-counting.
    # The description ends with "{SSD" -- one unmatched open brace.
    html = '<script>window.initialData = {"desc": "512GB {SSD", "n": 1};\n</script>'
    result = _parse_init_data(html)
    assert result["desc"] == "512GB {SSD"
    assert result["n"] == 1


@pytest.mark.unit
def test_oid_to_date_extracts_year() -> None:
    assert oid_to_date("6a26fd02ffffffffffffffff").year == 2026
    assert oid_to_date("5ff12340ffffffffffffffff").year == 2021
    assert oid_to_date("6788f600ffffffffffffffff").year == 2025


@pytest.mark.unit
def test_ikman_scraper_satisfies_protocol(tmp_path: Path) -> None:
    scraper: Scraper = IkmanScraper(CATEGORY_URL, cache_dir=tmp_path)
    assert isinstance(scraper, Scraper)


@pytest.mark.unit
@respx.mock
def test_scraper_yields_listings_within_cutoff(tmp_path: Path) -> None:
    # Fixture SERP has 3 ads: 2026, 2025, 2021. Cutoff=2026 -> only the 2026 one passes.
    respx.get(CATEGORY_URL).mock(return_value=httpx.Response(200, text=SERP_HTML))
    respx.get(AD_URL).mock(return_value=httpx.Response(200, text=AD_HTML))

    scraper = IkmanScraper(CATEGORY_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0)
    listings = list(scraper.scrape())

    assert len(listings) == 1
    assert listings[0].title == "Dell i5 8th Gen Laptop"
    assert listings[0].price_lkr == 75900.0
    assert listings[0].source_url == AD_URL


@pytest.mark.unit
@respx.mock
def test_scraper_saves_raw_serp_to_cache(tmp_path: Path) -> None:
    respx.get(CATEGORY_URL).mock(return_value=httpx.Response(200, text=SERP_HTML))
    respx.get(AD_URL).mock(return_value=httpx.Response(200, text=AD_HTML))

    IkmanScraper(CATEGORY_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0).scrape()
    # consume the iterator
    list(IkmanScraper(CATEGORY_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0).scrape())

    serp_file = tmp_path / "serp" / "page_0001.json"
    assert serp_file.exists()
    data = json.loads(serp_file.read_text())
    assert isinstance(data, list)
    assert data[0]["id"] == "6a26fd02ffffffffffffffff"


@pytest.mark.unit
@respx.mock
def test_scraper_saves_raw_ad_to_cache(tmp_path: Path) -> None:
    respx.get(CATEGORY_URL).mock(return_value=httpx.Response(200, text=SERP_HTML))
    respx.get(AD_URL).mock(return_value=httpx.Response(200, text=AD_HTML))

    list(IkmanScraper(CATEGORY_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0).scrape())

    ad_file = tmp_path / "ads" / "dell-i5-8th-gen-for-sale-colombo.json"
    assert ad_file.exists()
    ad = json.loads(ad_file.read_text())
    assert ad["title"] == "Dell i5 8th Gen Laptop"


@pytest.mark.unit
@respx.mock
def test_scraper_skips_cached_ad_on_second_run(tmp_path: Path) -> None:
    # First run: fetches the ad page.
    respx.get(CATEGORY_URL).mock(return_value=httpx.Response(200, text=SERP_HTML))
    respx.get(AD_URL).mock(return_value=httpx.Response(200, text=AD_HTML))
    list(IkmanScraper(CATEGORY_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0).scrape())

    # Second run: cursor matches 2026 ad -> no new listings.
    respx.get(CATEGORY_URL).mock(return_value=httpx.Response(200, text=SERP_HTML))
    listings = list(
        IkmanScraper(CATEGORY_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0).scrape()
    )
    assert listings == []


@pytest.mark.unit
@respx.mock
def test_scraper_yields_raw_listing_type(tmp_path: Path) -> None:
    respx.get(CATEGORY_URL).mock(return_value=httpx.Response(200, text=SERP_HTML))
    respx.get(AD_URL).mock(return_value=httpx.Response(200, text=AD_HTML))

    listings = list(
        IkmanScraper(CATEGORY_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0).scrape()
    )
    assert all(isinstance(item, RawListing) for item in listings)


# URL with no page= param -- scraper must append &page=N for pages > 1.
_NO_PAGE_URL = (
    "https://ikman.lk/en/ads/sri-lanka/computers-tablets?sort=date&order=desc&subcategory=laptops"
)


@pytest.mark.unit
@respx.mock
def test_fetch_single_ad_returns_raw_listing() -> None:
    respx.get(AD_URL).mock(return_value=httpx.Response(200, text=AD_HTML))
    listing = fetch_single_ad(AD_URL)
    assert listing is not None
    assert listing.title == "Dell i5 8th Gen Laptop"
    assert listing.price_lkr == 75900.0
    assert listing.source_url == AD_URL


@pytest.mark.unit
@respx.mock
def test_fetch_single_ad_returns_none_on_invalid_url() -> None:
    listing = fetch_single_ad("https://example.com/not-an-ikman-ad")
    assert listing is None


@pytest.mark.unit
@respx.mock
def test_fetch_single_ad_returns_none_on_http_error() -> None:
    respx.get(AD_URL).mock(return_value=httpx.Response(404))
    listing = fetch_single_ad(AD_URL)
    assert listing is None


@pytest.mark.unit
@respx.mock
def test_scraper_appends_page_param_when_absent(tmp_path: Path) -> None:
    # Page 1 uses the URL as-is; subsequent pages must append &page=N.
    respx.get(_NO_PAGE_URL).mock(return_value=httpx.Response(200, text=SERP_HTML))
    respx.get(AD_URL).mock(return_value=httpx.Response(200, text=AD_HTML))

    list(IkmanScraper(_NO_PAGE_URL, cache_dir=tmp_path, cutoff_year=2026, delay_s=0).scrape())
    assert (tmp_path / "serp" / "page_0001.json").exists()
