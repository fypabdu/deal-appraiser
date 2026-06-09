"""ikman.lk scraper: paginate the laptops SERP, fetch detail pages, cache raw JSON."""

import json
import random
import re
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import structlog

from clasicheck.domain.models import RawListing

log = structlog.get_logger(__name__)

_BASE = "https://ikman.lk"
_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
# Regex to extract window.initialData JSON from any ikman page.
_INIT_DATA_RE = re.compile(r"window\.initialData\s*=\s*")


def oid_to_date(oid: str) -> datetime:
    """Return the UTC datetime encoded in the first 4 bytes of a MongoDB ObjectID."""
    ts = int(oid[:8], 16)
    return datetime.fromtimestamp(ts, tz=UTC)


def _parse_init_data(html: str) -> dict[str, Any]:
    """Extract and parse the window.initialData JSON object from an ikman page."""
    m = _INIT_DATA_RE.search(html)
    if not m:
        raise ValueError("window.initialData not found in page")
    start = m.end()
    # raw_decode handles nested braces inside string values correctly; brace
    # counting does not (an unbalanced "{" in a description would mis-slice).
    result, _ = json.JSONDecoder().raw_decode(html, start)
    return result  # type: ignore[no-any-return]


def _price_to_float(price_str: str) -> float | None:
    """Parse 'Rs 75,900' -> 75900.0. Returns None on failure."""
    cleaned = re.sub(r"[^\d.]", "", price_str.replace(",", ""))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def fetch_single_ad(url: str, *, client: httpx.Client | None = None) -> RawListing | None:
    """Fetch one ikman.lk ad by its full URL and return a RawListing.

    Creates a short-lived httpx client if none is provided. Returns None when
    the URL is not a recognised ikman ad, the fetch fails, or the ad is
    missing required fields.
    """
    match = re.search(r"/en/ad/([^/?#]+)", url)
    if not match:
        log.warning("ikman.fetch_single.invalid_url", url=url)
        return None
    slug = match.group(1)
    own_client = client is None
    _client = client or httpx.Client(headers={"User-Agent": _UA}, follow_redirects=True, timeout=60)
    try:
        html = _client.get(f"{_BASE}/en/ad/{slug}").raise_for_status().text
        data = _parse_init_data(html)
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("ikman.fetch_single.failed", slug=slug, error=str(exc))
        return None
    finally:
        if own_client:
            _client.close()

    ad_block = data.get("adDetail", {})
    if ad_block.get("type") != "Success":
        log.warning("ikman.fetch_single.not_found", slug=slug)
        return None
    ad: dict[str, Any] = ad_block["data"]["ad"]
    title = ad.get("title", "")
    description = ad.get("description", "")
    money = ad.get("money") or {}
    price_lkr = _price_to_float(money.get("amount", ""))
    if not price_lkr or not title:
        log.warning("ikman.fetch_single.incomplete", slug=slug)
        return None
    return RawListing(
        title=title,
        description=description,
        price_lkr=price_lkr,
        source_url=f"{_BASE}/en/ad/{slug}",
    )


class IkmanScraper:
    """Scrape laptop listings from ikman.lk with caching and incremental updates.

    On first run paginates up to max_pages or until ads older than cutoff_year.
    On subsequent runs stops when the stored cursor ID is encountered -- only
    yielding ads posted since the last run.

    Raw SERP and ad-detail JSON are written to cache_dir before any domain
    conversion, enabling reprocessing without re-scraping.
    """

    def __init__(
        self,
        category_url: str,
        *,
        cache_dir: Path,
        cutoff_year: int = 2020,
        max_pages: int = 400,
        delay_s: float = 3.0,
        delay_jitter_s: float = 1.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._category_url = category_url
        self._cache_dir = cache_dir
        self._cutoff_year = cutoff_year
        self._max_pages = max_pages
        self._delay_s = delay_s
        self._delay_jitter_s = delay_jitter_s
        self._client = client or httpx.Client(
            headers={"User-Agent": _UA}, follow_redirects=True, timeout=60
        )
        (cache_dir / "serp").mkdir(parents=True, exist_ok=True)
        (cache_dir / "ads").mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ public

    def scrape(self) -> Iterator[RawListing]:
        """Yield RawListings for new ads not yet in the cache."""
        cursor_id = self._load_cursor()
        new_cursor_id: str | None = None

        for page_num in range(1, self._max_pages + 1):
            entries, stop = self._fetch_serp_page(page_num)
            for entry in entries:
                oid_year = oid_to_date(entry["id"]).year
                if entry["id"] == cursor_id:
                    log.info(
                        "ikman.scraper.cursor_reached",
                        page=page_num,
                        cursor_id=cursor_id,
                    )
                    if new_cursor_id:
                        self._save_cursor(new_cursor_id)
                    return
                if oid_year < self._cutoff_year:
                    log.info(
                        "ikman.scraper.cutoff_reached",
                        page=page_num,
                        oid_year=oid_year,
                        cutoff=self._cutoff_year,
                    )
                    if new_cursor_id:
                        self._save_cursor(new_cursor_id)
                    return
                # First non-featured/non-top ad becomes the new cursor.
                if (
                    new_cursor_id is None
                    and not entry.get("isFeaturedAd")
                    and not entry.get("isTopAd")
                ):
                    new_cursor_id = entry["id"]

                slug = entry["slug"]
                ad_raw = self._fetch_ad(slug)
                if ad_raw is None:
                    continue
                listed_at = oid_to_date(entry["id"]).date().isoformat()
                listing = self._to_raw_listing(ad_raw, listed_at=listed_at)
                if listing:
                    yield listing

            if stop:
                break
            if page_num < self._max_pages:
                time.sleep(self._delay_s)

        if new_cursor_id:
            self._save_cursor(new_cursor_id)

    # ----------------------------------------------------------------- private

    def _fetch_serp_page(self, page_num: int) -> tuple[list[dict[str, Any]], bool]:
        """Return (entries, stop) where stop=True means no need to continue paging."""
        cache_file = self._cache_dir / "serp" / f"page_{page_num:04d}.json"
        if cache_file.exists():
            entries: list[dict[str, Any]] = json.loads(cache_file.read_text())
            log.debug("ikman.serp.cache_hit", page=page_num)
        else:
            # Replace an existing page= param, or append one for pages > 1.
            if re.search(r"page=\d+", self._category_url):
                url = re.sub(r"page=\d+", f"page={page_num}", self._category_url)
            elif page_num > 1:
                sep = "&" if "?" in self._category_url else "?"
                url = f"{self._category_url}{sep}page={page_num}"
            else:
                url = self._category_url
            html = self._get(url)
            data = _parse_init_data(html)
            ads_block = data.get("serp", {}).get("ads", {})
            if ads_block.get("type") != "Success":
                return [], True
            ads_data = ads_block["data"]
            entries = ads_data.get("ads", [])
            cache_file.write_text(json.dumps(entries, ensure_ascii=False))
            log.info("ikman.serp.fetched", page=page_num, count=len(entries))

        if not entries:
            return [], True
        return entries, False

    def _fetch_ad(self, slug: str) -> dict[str, Any] | None:
        """Fetch and cache an ad detail page; return the raw ad dict or None."""
        cache_file = self._cache_dir / "ads" / f"{slug}.json"
        if cache_file.exists():
            cached: dict[str, Any] = json.loads(cache_file.read_text())
            return cached

        url = f"{_BASE}/en/ad/{slug}"
        jitter = random.uniform(0, self._delay_jitter_s)
        time.sleep(self._delay_s + jitter)
        try:
            html = self._get(url)
        except httpx.HTTPError as exc:
            # Skip ads that are persistently unreachable after retries.
            log.warning("ikman.ad.fetch_failed", slug=slug, error=str(exc))
            return None
        try:
            data = _parse_init_data(html)
        except ValueError:
            log.warning("ikman.ad.parse_error", slug=slug)
            return None
        ad_block = data.get("adDetail", {})
        if ad_block.get("type") != "Success":
            log.warning("ikman.ad.not_found", slug=slug)
            return None
        ad: dict[str, Any] = ad_block["data"]["ad"]
        cache_file.write_text(json.dumps(ad, ensure_ascii=False))
        log.info("ikman.ad.fetched", slug=slug)
        return ad

    def _to_raw_listing(
        self, ad: dict[str, Any], *, listed_at: str | None = None
    ) -> RawListing | None:
        title = ad.get("title", "")
        description = ad.get("description", "")
        slug = ad.get("slug", "")
        money = ad.get("money") or {}
        price_str = money.get("amount", "")
        price_lkr = _price_to_float(price_str)
        if not price_lkr or not title:
            log.warning("ikman.ad.skip_incomplete", slug=slug)
            return None
        return RawListing(
            title=title,
            description=description,
            price_lkr=price_lkr,
            source_url=f"{_BASE}/en/ad/{slug}",
            listed_at=listed_at,
        )

    def _get(self, url: str, *, retries: int = 4, backoff_base_s: float = 8.0) -> str:
        """Fetch URL with exponential-backoff retry on transient errors (5xx, network).

        Wait formula: backoff_base_s * 2^(attempt-1) + uniform jitter [0, 5s].
        Attempts 1-4 => ~8s, ~16s, ~32s, ~64s before giving up.
        """
        last_exc: httpx.HTTPError | None = None
        for attempt in range(1, retries + 1):
            try:
                response = self._client.get(url)
                response.raise_for_status()
                return response.text  # type: ignore[no-any-return]
            except httpx.HTTPStatusError as exc:
                # 5xx are transient; 4xx are permanent -- no point retrying.
                if exc.response.status_code < 500:
                    log.error("ikman.http_error", url=url, error=str(exc))
                    raise
                last_exc = exc
                log.warning(
                    "ikman.http_retry",
                    url=url,
                    status=exc.response.status_code,
                    attempt=attempt,
                    retries=retries,
                )
            except httpx.HTTPError as exc:
                last_exc = exc
                log.warning("ikman.http_retry", url=url, error=str(exc), attempt=attempt)
            if attempt < retries:
                wait = backoff_base_s * (2 ** (attempt - 1)) + random.uniform(0, 5)
                log.info("ikman.http_backoff", url=url, wait_s=round(wait, 1), attempt=attempt)
                time.sleep(wait)
        log.error("ikman.http_error", url=url, error=str(last_exc), attempts=retries)
        raise last_exc  # type: ignore[misc]

    def _cursor_file(self) -> Path:
        return self._cache_dir / "cursor.json"

    def _load_cursor(self) -> str | None:
        f = self._cursor_file()
        if f.exists():
            data: dict[str, Any] = json.loads(f.read_text())
            raw = data.get("newest_id")
            return str(raw) if raw is not None else None
        return None

    def _save_cursor(self, newest_id: str) -> None:
        self._cursor_file().write_text(
            json.dumps(
                {
                    "newest_id": newest_id,
                    "saved_at": datetime.now(tz=UTC).isoformat(),
                },
                ensure_ascii=False,
            )
        )
        log.info("ikman.cursor.saved", newest_id=newest_id)
