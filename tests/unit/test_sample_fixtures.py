"""Validates the shape and diversity of tests/fixtures/sample_listings.json."""

import json
from pathlib import Path

import pytest

from clasicheck.domain.taxonomy import canonicalize_gpu

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "sample_listings.json"


@pytest.mark.unit
def test_fixture_has_minimum_listings() -> None:
    data = json.loads(_FIXTURE.read_text())
    assert len(data) >= 20


@pytest.mark.unit
def test_fixture_has_required_fields() -> None:
    data = json.loads(_FIXTURE.read_text())
    for entry in data:
        assert "title" in entry
        assert "description" in entry
        assert "price_lkr" in entry
        assert "source_url" in entry
        assert entry["price_lkr"] > 0


@pytest.mark.unit
def test_fixture_covers_three_gpu_tiers() -> None:
    data = json.loads(_FIXTURE.read_text())
    tiers: set[str] = set()
    for entry in data:
        combined = entry["title"] + " " + entry["description"]
        for keyword, raw_gpu in [
            ("RTX 3060", "NVIDIA RTX 3060"),
            ("RTX 3070", "NVIDIA RTX 3070"),
            ("RTX 3080", "NVIDIA RTX 3080"),
            ("GTX 1660", "NVIDIA GTX 1660 Ti"),
            ("GTX 1650", "NVIDIA GTX 1650"),
            ("Iris Xe", "Intel Iris Xe"),
            ("Vega", "Radeon Vega"),
            ("Arc", "Intel Arc"),
        ]:
            if keyword in combined:
                tier, _ = canonicalize_gpu(raw_gpu)
                tiers.add(tier)
                break
    assert len(tiers) >= 3, f"Expected 3+ GPU tiers, got: {tiers}"
