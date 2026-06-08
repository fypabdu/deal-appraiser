"""Structural checks for docs/ARCHITECTURE.md."""

from pathlib import Path

import pytest

ARCH = (Path(__file__).parent.parent.parent / "docs" / "ARCHITECTURE.md").read_text()

_EM_DASH = chr(0x2014)


@pytest.mark.unit
def test_no_em_dashes() -> None:
    assert _EM_DASH not in ARCH, "ARCHITECTURE.md contains em dash"


@pytest.mark.unit
def test_ikman_scraper_documented() -> None:
    assert "ikman" in ARCH.lower()


@pytest.mark.unit
def test_cursor_documented() -> None:
    assert "cursor" in ARCH.lower()


@pytest.mark.unit
def test_background_job_documented() -> None:
    assert "background" in ARCH.lower()
