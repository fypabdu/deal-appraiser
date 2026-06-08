"""Structural checks for README.md: completeness and formatting."""

from pathlib import Path

import pytest

README = (Path(__file__).parent.parent.parent / "README.md").read_text()

# Build the em dash via chr() so this source file does not trigger the
# pre-commit hook that bans the literal character.
_EM_DASH = chr(0x2014)


@pytest.mark.unit
def test_no_em_dashes() -> None:
    assert _EM_DASH not in README, "README contains em dash"


@pytest.mark.unit
def test_make_setup_present() -> None:
    assert "make setup" in README


@pytest.mark.unit
def test_make_run_api_present() -> None:
    assert "make run-api" in README


@pytest.mark.unit
def test_live_scraping_url_option_present() -> None:
    assert "--url" in README


@pytest.mark.unit
def test_ingest_start_endpoint_present() -> None:
    assert "/ingest/start" in README


@pytest.mark.unit
def test_env_example_mentioned() -> None:
    assert ".env.example" in README
