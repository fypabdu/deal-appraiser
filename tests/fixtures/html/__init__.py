"""HTML fixture stubs for ikman.lk scraper tests."""

from pathlib import Path

_DIR = Path(__file__).parent

SERP_HTML: str = (_DIR / "ikman_serp.html").read_text()
AD_HTML: str = (_DIR / "ikman_ad.html").read_text()
